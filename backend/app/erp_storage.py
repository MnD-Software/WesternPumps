"""Attachment bytes: a local vault, or the database where the disk is temporary.

Reads fall back to the other store, so switching the setting never hides
attachments that were saved before the change."""
import os
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.erp_operations_models import DocumentBlob


def vault() -> Path:
    return Path(os.environ.get("ERP_DOCUMENT_DIR") or Path(__file__).resolve().parents[1] / "uploads" / "erp")


def storage_mode() -> str:
    """`local` or `database`. Render's disk is wiped on every restart, so it
    defaults to the database there unless a persistent directory is configured."""
    chosen = os.environ.get("ERP_DOCUMENT_STORAGE", "").strip().lower()
    if chosen in {"local", "database"}:
        return chosen
    return "database" if os.environ.get("RENDER") and not os.environ.get("ERP_DOCUMENT_DIR") else "local"


def store(db: Session, tenant_id: int, key: str, content: bytes) -> None:
    if storage_mode() == "database":
        db.add(DocumentBlob(storage_key=key, tenant_id=tenant_id, content=content))
        return
    vault().mkdir(parents=True, exist_ok=True)
    (vault() / key).write_bytes(content)


def discard(key: str) -> None:
    """Remove a local file whose database record failed to save."""
    (vault() / key).unlink(missing_ok=True)


def load(db: Session, key: str) -> bytes | None:
    path = vault() / key
    if path.is_file():
        return path.read_bytes()
    return db.scalar(select(DocumentBlob.content).where(DocumentBlob.storage_key == key))


def available(db: Session, key: str) -> bool:
    if (vault() / key).is_file():
        return True
    return db.scalar(select(DocumentBlob.storage_key).where(DocumentBlob.storage_key == key)) is not None
