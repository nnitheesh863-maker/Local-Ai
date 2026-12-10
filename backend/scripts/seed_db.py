"""Seed starter conversations and messages into MongoDB Atlas."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.database import chat_repository

SEED_CONVERSATIONS = [
    {
        "title": "Quantized Qwen2.5 Architecture",
        "messages": [
            {
                "role": "user",
                "content": "How does quantization work in this chatbot backend?",
                "meta": None,
            },
            {
                "role": "assistant",
                "content": (
                    "This backend loads **Qwen/Qwen2.5-0.5B-Instruct** using hardware-aware quantization:\n\n"
                    "- On **CUDA GPUs**, it loads 4-bit NF4 weights via `bitsandbytes` (`BitsAndBytesConfig(load_in_4bit=True)`).\n"
                    "- On **CPU hosts** like Render web services, it applies PyTorch dynamic **INT8** quantization across `torch.nn.Linear` layers.\n\n"
                    "Every turn is formatted with the Instruct chat template and stored in MongoDB so previous context stays intact."
                ),
                "meta": {
                    "quantization": "INT8 Dynamic (CPU)",
                    "latency_ms": 215,
                    "tokens_generated": 78,
                },
            },
        ],
    },
    {
        "title": "Render & Vercel Deployment Checklist",
        "messages": [
            {
                "role": "user",
                "content": "Summarize how the Render backend and Vercel frontend connect together.",
                "meta": None,
            },
            {
                "role": "assistant",
                "content": (
                    "Here is how both deployments align:\n\n"
                    "- **Render (`backend/`)**: Runs FastAPI with Uvicorn on `$PORT`, connects to MongoDB Atlas via `MONGODB_URI`, and exposes `/health`, `/api/conversations`, and `/api/chat`.\n"
                    "- **Vercel (`frontend/`)**: Serves the static HTML/CSS/JS studio interface and points `API_BASE_URL` in `frontend/config.js` (or the UI's Backend Endpoint modal) to your Render service URL."
                ),
                "meta": {
                    "quantization": "INT8 Dynamic (CPU)",
                    "latency_ms": 194,
                    "tokens_generated": 72,
                },
            },
        ],
    },
    {
        "title": "MongoDB Context Memory Demo",
        "messages": [
            {
                "role": "user",
                "content": "Remember that our project codename is Obsidian Lattice.",
                "meta": None,
            },
            {
                "role": "assistant",
                "content": (
                    "Got it — I have noted **Obsidian Lattice** as the project codename in this thread. "
                    "Because messages are persisted in MongoDB, resuming this conversation later will keep that context available."
                ),
                "meta": {
                    "quantization": "INT8 Dynamic (CPU)",
                    "latency_ms": 142,
                    "tokens_generated": 41,
                },
            },
        ],
    },
]


def seed_database(force: bool = False) -> None:
    chat_repository.connect()
    if not chat_repository.mongodb_connected:
        raise RuntimeError(
            "Failed to connect to MongoDB. Check MONGODB_URI in backend/.env and network/Atlas IP allowlist."
        )

    existing = chat_repository.list_conversations(limit=1)
    if existing and not force:
        print(
            f"Database '{settings.mongodb_db}' already has conversations. Skipping seed (pass --force to add anyway)."
        )
        return

    created_count = 0
    message_count = 0
    for item in SEED_CONVERSATIONS:
        conv = chat_repository.create_conversation(title=item["title"])
        created_count += 1
        for msg in item["messages"]:
            chat_repository.append_message(
                conversation_id=conv["id"],
                role=msg["role"],
                content=msg["content"],
                meta=msg.get("meta"),
            )
            message_count += 1

    print(
        f"Seeded {created_count} conversations and {message_count} messages into MongoDB database '{settings.mongodb_db}'."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed MongoDB with starter chatbot threads.")
    parser.add_argument("--force", action="store_true", help="Insert seed threads even if data exists.")
    args = parser.parse_args()
    try:
        seed_database(force=args.force)
    finally:
        chat_repository.close()


if __name__ == "__main__":
    main()
