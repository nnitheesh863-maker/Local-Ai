from __future__ import annotations

from contextlib import asynccontextmanager
import logging
import sys

from fastapi import FastAPI, HTTPException, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import chat_repository
from .model_service import model_service
from .schemas import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
    ConversationCreate,
    ConversationDetail,
    ConversationSummary,
    ConversationUpdate,
    HealthResponse,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    chat_repository.connect()
    if settings.load_model_on_startup:
        if sys.platform == "win32":
            model_service.load_model()
        else:
            model_service.start_background_load()
    yield
    chat_repository.close()


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["System"])
async def root() -> dict[str, str]:
    return {
        "service": settings.app_name,
        "health": "/health",
        "docs": "/docs",
    }


@app.get("/favicon.ico", include_in_schema=False)
async def favicon() -> Response:
    return Response(status_code=204)


@app.get("/health", response_model=HealthResponse, tags=["System"])
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        model_status=model_service.status,
        model_id=settings.model_id,
        model_source=model_service.model_source,
        quantization_mode=model_service.quantization_mode,
        device=model_service.device,
        storage_mode=chat_repository.storage_mode,
        mongodb_connected=chat_repository.mongodb_connected,
        detail={"error": model_service.error_message} if model_service.error_message else None,
    )


@app.get("/api/conversations", response_model=list[ConversationSummary], tags=["Conversations"])
async def list_conversations() -> list[ConversationSummary]:
    items = await run_in_threadpool(chat_repository.list_conversations)
    return [ConversationSummary(**item) for item in items]


@app.post("/api/conversations", response_model=ConversationSummary, tags=["Conversations"])
async def create_conversation(payload: ConversationCreate) -> ConversationSummary:
    item = await run_in_threadpool(
        chat_repository.create_conversation,
        payload.title,
        payload.system_prompt,
    )
    return ConversationSummary(**item)


@app.get(
    "/api/conversations/{conversation_id}",
    response_model=ConversationDetail,
    tags=["Conversations"],
)
async def get_conversation(conversation_id: str) -> ConversationDetail:
    item = await run_in_threadpool(chat_repository.get_conversation, conversation_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return ConversationDetail(**item)


@app.patch(
    "/api/conversations/{conversation_id}",
    response_model=ConversationSummary,
    tags=["Conversations"],
)
async def rename_conversation(
    conversation_id: str, payload: ConversationUpdate
) -> ConversationSummary:
    item = await run_in_threadpool(
        chat_repository.update_conversation_title,
        conversation_id,
        payload.title,
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return ConversationSummary(**item)


@app.delete("/api/conversations/{conversation_id}", tags=["Conversations"])
async def delete_conversation(conversation_id: str) -> dict[str, bool]:
    deleted = await run_in_threadpool(chat_repository.delete_conversation, conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"deleted": True}


@app.post("/api/chat", response_model=ChatResponse, tags=["Chat"])
async def chat(payload: ChatRequest) -> ChatResponse:
    text = payload.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    conversation_id = payload.conversation_id
    existing = (
        await run_in_threadpool(chat_repository.get_conversation, conversation_id)
        if conversation_id
        else None
    )
    if existing is None:
        existing = await run_in_threadpool(
            chat_repository.create_conversation,
            None,
            payload.system_prompt,
        )
        conversation_id = existing["id"]
        existing["messages"] = []

    history = existing.get("messages", [])[-settings.max_history_messages :]
    system_prompt = (payload.system_prompt or existing.get("system_prompt") or settings.default_system_prompt).strip()

    user_msg = await run_in_threadpool(
        chat_repository.append_message,
        conversation_id,
        "user",
        text,
        None,
    )

    try:
        reply_text, meta = model_service.generate_reply(
            history,
            text,
            system_prompt,
            payload.max_new_tokens,
            payload.temperature,
        )
    except RuntimeError as exc:
        status_code = 503 if model_service.status in {"low_memory", "loading"} else 500
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Model inference failed: {exc}") from exc

    assistant_msg = await run_in_threadpool(
        chat_repository.append_message,
        conversation_id,
        "assistant",
        reply_text,
        meta,
    )

    updated_conv = await run_in_threadpool(chat_repository.get_conversation, conversation_id)
    assert updated_conv is not None
    updated_conv.pop("messages", None)

    return ChatResponse(
        conversation=ConversationSummary(**updated_conv),
        user_message=ChatMessage(**user_msg),
        assistant_message=ChatMessage(**assistant_msg),
    )
