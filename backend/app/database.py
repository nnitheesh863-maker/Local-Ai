from __future__ import annotations

from datetime import datetime, timezone
import logging
from threading import Lock
from typing import Any
from uuid import uuid4

from pymongo import DESCENDING, ASCENDING, MongoClient
from pymongo.errors import PyMongoError

from .config import settings

logger = logging.getLogger(__name__)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _make_title(text: str) -> str:
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return "New Chat"
    return cleaned[:56] + ("..." if len(cleaned) > 56 else "")


class ChatRepository:
    """Stores conversations and chat messages in MongoDB with an in-memory fallback."""

    def __init__(self) -> None:
        self._client: MongoClient | None = None
        self._db = None
        self._conversations = None
        self._messages = None
        self._memory_conversations: dict[str, dict[str, Any]] = {}
        self._memory_messages: dict[str, list[dict[str, Any]]] = {}
        self._lock = Lock()
        self.storage_mode = "memory"
        self.mongodb_connected = False

    def connect(self) -> None:
        uri = settings.mongodb_uri.strip()
        if not uri:
            logger.warning(
                "MONGODB_URI is not set. Using in-memory storage (chats will not persist across restarts)."
            )
            self.storage_mode = "memory"
            self.mongodb_connected = False
            return

        try:
            client = MongoClient(uri, serverSelectionTimeoutMS=5000)
            client.admin.command("ping")
            db = client[settings.mongodb_db]
            conversations = db["conversations"]
            messages = db["messages"]

            conversations.create_index([("updated_at", DESCENDING)])
            messages.create_index([("conversation_id", ASCENDING), ("created_at", ASCENDING)])

            self._client = client
            self._db = db
            self._conversations = conversations
            self._messages = messages
            self.storage_mode = "mongodb"
            self.mongodb_connected = True
            logger.info("Connected to MongoDB database '%s'.", settings.mongodb_db)
        except PyMongoError as exc:
            logger.error("MongoDB connection failed (%s). Falling back to in-memory storage.", exc)
            self._client = None
            self.storage_mode = "memory"
            self.mongodb_connected = False

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    @staticmethod
    def _serialize_conversation(doc: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": str(doc["_id"]),
            "title": doc.get("title", "New Chat"),
            "system_prompt": doc.get("system_prompt", settings.default_system_prompt),
            "created_at": doc["created_at"],
            "updated_at": doc["updated_at"],
            "message_count": doc.get("message_count", 0),
            "last_message_preview": doc.get("last_message_preview", ""),
        }

    @staticmethod
    def _serialize_message(doc: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": str(doc["_id"]),
            "conversation_id": doc["conversation_id"],
            "role": doc["role"],
            "content": doc["content"],
            "created_at": doc["created_at"],
            "meta": doc.get("meta"),
        }

    def list_conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        if self.mongodb_connected and self._conversations is not None:
            cursor = self._conversations.find().sort("updated_at", DESCENDING).limit(limit)
            return [self._serialize_conversation(doc) for doc in cursor]

        with self._lock:
            items = sorted(
                self._memory_conversations.values(),
                key=lambda item: item["updated_at"],
                reverse=True,
            )[:limit]
            return [self._serialize_conversation(item) for item in items]

    def create_conversation(
        self, title: str | None = None, system_prompt: str | None = None
    ) -> dict[str, Any]:
        now = _utc_now_iso()
        doc = {
            "_id": uuid4().hex,
            "title": (title or "").strip() or "New Chat",
            "system_prompt": (system_prompt or "").strip() or settings.default_system_prompt,
            "created_at": now,
            "updated_at": now,
            "message_count": 0,
            "last_message_preview": "",
        }
        if self.mongodb_connected and self._conversations is not None:
            self._conversations.insert_one(doc)
        else:
            with self._lock:
                self._memory_conversations[doc["_id"]] = doc
                self._memory_messages[doc["_id"]] = []
        return self._serialize_conversation(doc)

    def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        if self.mongodb_connected and self._conversations is not None and self._messages is not None:
            doc = self._conversations.find_one({"_id": conversation_id})
            if not doc:
                return None
            msgs = list(
                self._messages.find({"conversation_id": conversation_id}).sort("created_at", ASCENDING)
            )
            result = self._serialize_conversation(doc)
            result["messages"] = [self._serialize_message(m) for m in msgs]
            return result

        with self._lock:
            doc = self._memory_conversations.get(conversation_id)
            if not doc:
                return None
            msgs = self._memory_messages.get(conversation_id, [])
            result = self._serialize_conversation(doc)
            result["messages"] = [self._serialize_message(m) for m in msgs]
            return result

    def update_conversation_title(self, conversation_id: str, title: str) -> dict[str, Any] | None:
        cleaned = title.strip()
        now = _utc_now_iso()
        if self.mongodb_connected and self._conversations is not None:
            res = self._conversations.find_one_and_update(
                {"_id": conversation_id},
                {"$set": {"title": cleaned, "updated_at": now}},
                return_document=True,
            )
            return self._serialize_conversation(res) if res else None

        with self._lock:
            doc = self._memory_conversations.get(conversation_id)
            if not doc:
                return None
            doc["title"] = cleaned
            doc["updated_at"] = now
            return self._serialize_conversation(doc)

    def delete_conversation(self, conversation_id: str) -> bool:
        if self.mongodb_connected and self._conversations is not None and self._messages is not None:
            res = self._conversations.delete_one({"_id": conversation_id})
            self._messages.delete_many({"conversation_id": conversation_id})
            return res.deleted_count > 0

        with self._lock:
            existed = conversation_id in self._memory_conversations
            self._memory_conversations.pop(conversation_id, None)
            self._memory_messages.pop(conversation_id, None)
            return existed

    def append_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = _utc_now_iso()
        msg_doc = {
            "_id": uuid4().hex,
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "created_at": now,
            "meta": meta,
        }
        preview = " ".join(content.strip().split())[:100]

        if self.mongodb_connected and self._conversations is not None and self._messages is not None:
            self._messages.insert_one(msg_doc)
            conv = self._conversations.find_one({"_id": conversation_id})
            update_fields: dict[str, Any] = {
                "updated_at": now,
                "last_message_preview": preview,
            }
            if conv and conv.get("title") == "New Chat" and role == "user":
                update_fields["title"] = _make_title(content)
            self._conversations.update_one(
                {"_id": conversation_id},
                {"$set": update_fields, "$inc": {"message_count": 1}},
            )
        else:
            with self._lock:
                self._memory_messages.setdefault(conversation_id, []).append(msg_doc)
                conv = self._memory_conversations.get(conversation_id)
                if conv is not None:
                    if conv.get("title") == "New Chat" and role == "user":
                        conv["title"] = _make_title(content)
                    conv["updated_at"] = now
                    conv["last_message_preview"] = preview
                    conv["message_count"] = conv.get("message_count", 0) + 1

        return self._serialize_message(msg_doc)


chat_repository = ChatRepository()
