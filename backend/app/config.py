from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BACKEND_DIR / ".env"), extra="ignore")

    app_name: str = "Assura"
    groq_api_key: str = ""
    groq_text_model: str = "openai/gpt-oss-120b"
    groq_vision_model: str = "qwen/qwen3.8-27b"
    groq_stt_model: str = "whisper-large-v3-turbo"   # speech to text for the patient voice assistant (English)
    groq_stt_model_indic: str = "whisper-large-v3"   # the full model for Tamil, Telugu, Malayalam, Kannada, Hindi: the turbo model is much weaker on them
    # Used automatically when the primary model's free-tier daily token quota is exhausted.
    groq_fallback_model: str = "openai/gpt-oss-20b"
    # Backup for the patient assistant only: answers when Groq is rate limited or slow. Empty key = not used.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"   # about 2 s per answer; gemini-helium took 4-12 s, past our time limit
    gemini_effort: str = "minimal"       # not every Gemini model accepts "minimal"; use "low" with the others
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'assura.db').as_posix()}"
    llm_cache_dir: str = str(BACKEND_DIR / "llm_cache")
    uploads_dir: str = str(BACKEND_DIR / "uploads")
    auth_secret: str = "assura-demo-secret-change-me"   # signs hospital session tokens; override with AUTH_SECRET
    token_ttl_hours: int = 8
    llm_offline: bool = False  # True = cache only; never call the network
    allowed_origins: str = ""  # hosted frontend origin(s), comma separated, e.g. https://assura.vercel.app

    # Patient e-mail updates over SMTP. Leave SMTP_HOST empty to keep mail off (each message is still stored as "skipped").
    brevo_api_key: str = ""              # e-mail over HTTPS (port 443) for hosts that block SMTP, e.g. Render free tier
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_security: str = "starttls"      # starttls (port 587) | ssl (port 465) | none
    smtp_from: str = ""                  # defaults to SMTP_USER
    smtp_from_name: str = "Assura Claims"
    smtp_timeout: int = 15
    smtp_redirect_to: str = ""           # demo/testing: deliver every message to this inbox instead of the patient
    smtp_async: bool = True              # send in a background thread so a slow mail server never slows the API
    public_app_url: str = "http://localhost:5173"   # base of the links inside the e-mails

    # shown at the end of every mail. The defaults are placeholders that reach nobody: set real ones, or leave both empty to hide the block.
    support_phone: str = "1800-000-0000"
    support_email: str = "support@assura.example"

    @property
    def support_is_demo(self) -> bool:
        return self.support_email.strip().endswith(".example") or "000-0000" in self.support_phone

    @property
    def origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]


settings = Settings()
