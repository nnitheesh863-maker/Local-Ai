from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    app_name: str = "Quantized Qwen Instruct Chatbot API"
    port: int = 8000

    # CORS: comma-separated origins or "*" for quick Vercel preview testing
    cors_origins: str = "*"

    # MongoDB configuration
    mongodb_uri: str = ""
    mongodb_db: str = "local_ai_chatbot"

    # Model & quantization configuration (aligned with model.py, quantize.py, run_model.py)
    model_id: str = "Qwen/Qwen2.5-0.5B-Instruct"
    quantized_model_dir: str = str(BASE_DIR / "quantized_model")
    downloaded_model_dir: str = str(BASE_DIR / "downloaded_model")
    auto_download_model: bool = True
    use_4bit_quantization: bool = True
    enable_cpu_int8_quantization: bool = True
    load_model_on_startup: bool = True

    # Generation defaults
    default_system_prompt: str = (
        "You are a helpful, concise, and technically accurate AI assistant."
    )
    max_history_messages: int = 16
    default_max_new_tokens: int = 256
    default_temperature: float = 0.7

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        raw = self.cors_origins.strip()
        if not raw or raw == "*":
            return ["*"]
        return [origin.strip() for origin in raw.split(",") if origin.strip()]


settings = Settings()
