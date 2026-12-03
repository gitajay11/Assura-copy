from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BACKEND_DIR / ".env"), extra="ignore")

    app_name: str = "Assura"
    groq_api_key: str = ""
    groq_text_model: str = "openai/gpt-oss-120b"
    groq_vision_model: str = "qwen/qwen3.8-27b"
    # Used automatically when the primary model's free-tier daily token quota is exhausted.
    groq_fallback_model: str = "openai/gpt-oss-20b"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'assura.db').as_posix()}"
    llm_cache_dir: str = str(BACKEND_DIR / "llm_cache")
    uploads_dir: str = str(BACKEND_DIR / "uploads")
    auth_secret: str = "assura-demo-secret-change-me"   # signs hospital session tokens; override with AUTH_SECRET
    token_ttl_hours: int = 8
    llm_offline: bool = False  # True = cache only; never call the network
    allowed_origins: str = ""  # hosted frontend origin(s), comma separated, e.g. https://assura.vercel.app

    @property
    def origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]


settings = Settings()
