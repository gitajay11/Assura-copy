"""Claims and uploaded documents must survive a host that wipes its disk (Render free tier + Neon Postgres)."""
import shutil
from pathlib import Path

from sqlmodel import Session, select

from app import claims, models
from app.models import StoredFile, make_engine


def test_make_engine_normalises_postgres_urls():
    for url in ("postgres://u:p@h.neon.tech/db?sslmode=require", "postgresql://u:p@h.neon.tech/db?sslmode=require"):
        e = make_engine(url)
        assert e.dialect.name == "postgresql"
        assert e.url.drivername == "postgresql+psycopg2"
        assert e.url.host == "h.neon.tech"


def test_make_engine_keeps_sqlite():
    assert make_engine("sqlite://").dialect.name == "sqlite"


def test_uploads_are_restored_from_the_database(tmp_path, monkeypatch):
    monkeypatch.setattr(claims.settings, "uploads_dir", str(tmp_path))
    cid = 987654
    with Session(models.engine) as s:
        claims._save_files(s, cid, {"bill.pdf": b"%PDF-bill", "id.png": b"png-bytes"})
        s.commit()
    try:
        shutil.rmtree(tmp_path / str(cid))                       # the host restarted and lost its disk
        d = claims.claim_dir(cid)
        assert {p.name for p in d.iterdir()} == {"bill.pdf", "id.png"}
        assert (d / "bill.pdf").read_bytes() == b"%PDF-bill"
    finally:
        with Session(models.engine) as s:
            for r in s.exec(select(StoredFile).where(StoredFile.claim_id == cid)):
                s.delete(r)
            s.commit()


def test_reupload_replaces_the_stored_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(claims.settings, "uploads_dir", str(tmp_path))
    cid = 987655
    try:
        for data in (b"%PDF-old", b"%PDF-new"):
            with Session(models.engine) as s:
                claims._save_files(s, cid, {"bill.pdf": data})
                s.commit()
        shutil.rmtree(Path(tmp_path) / str(cid))
        assert (claims.claim_dir(cid) / "bill.pdf").read_bytes() == b"%PDF-new"
    finally:
        with Session(models.engine) as s:
            for r in s.exec(select(StoredFile).where(StoredFile.claim_id == cid)):
                s.delete(r)
            s.commit()
