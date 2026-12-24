import pytest
from fastapi.testclient import TestClient
from sqlmodel import create_engine

from app import models
from app.config import settings
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    """App on an empty throw-away database, offline (LLM answers come from the committed cache)."""
    monkeypatch.setattr(models, "engine", create_engine(f"sqlite:///{tmp_path / 't.db'}",
                                                        connect_args={"check_same_thread": False}))
    monkeypatch.setattr(settings, "uploads_dir", str(tmp_path / "up"))
    monkeypatch.setattr(settings, "llm_offline", True)
    monkeypatch.setattr(settings, "smtp_async", False)   # mail is sent inline so tests can read it straight away
    monkeypatch.setattr(settings, "smtp_host", "")        # never touch a real mail server
    monkeypatch.setattr(settings, "gemini_api_key", "")   # a real key in .env must not be used by tests
    with TestClient(app) as c:
        yield c
