from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import notify  # noqa: F401  (registers the e-mail hook on session commits)
from .api import router
from .config import settings
from .models import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    # extra origins (the hosted frontend) come from ALLOWED_ORIGINS, comma separated
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", *settings.origins],
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(router)


@app.get("/health")
def health():
    return {
        "app": settings.app_name,
        "status": "ok",
        "llm_configured": bool(settings.groq_api_key), "llm_backup_configured": bool(settings.gemini_api_key),
        "text_model": settings.groq_text_model,
        "vision_model": settings.groq_vision_model,
    }
