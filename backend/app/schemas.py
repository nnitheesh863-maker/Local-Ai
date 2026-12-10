from typing import Any, Literal
from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    system_prompt: str | None = Field(default=None, max_length=2000)


class ConversationUpdate(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)


class MessageMeta(BaseModel):
    quantization: str | None = None
    latency_ms: int | None = None
    tokens_generated: int | None = None


class ChatMessage(BaseModel):
    id: str
    conversation_id: str
    role: Literal["user", "assistant"]
    content: str
    created_at: str
    meta: MessageMeta | None = None


class ConversationSummary(BaseModel):
    id: str
    title: str
    system_prompt: str
    created_at: str
    updated_at: str
    message_count: int = 0
    last_message_preview: str = ""


class ConversationDetail(ConversationSummary):
    messages: list[ChatMessage] = Field(default_factory=list)


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    message: str = Field(..., min_length=1, max_length=8000)
    system_prompt: str | None = Field(default=None, max_length=2000)
    max_new_tokens: int = Field(default=256, ge=16, le=1024)
    temperature: float = Field(default=0.7, ge=0.0, le=1.5)


class ChatResponse(BaseModel):
    conversation: ConversationSummary
    user_message: ChatMessage
    assistant_message: ChatMessage


class HealthResponse(BaseModel):
    status: str
    model_status: str
    model_id: str
    model_source: str
    quantization_mode: str
    device: str
    storage_mode: str
    mongodb_connected: bool
    detail: dict[str, Any] | None = None
