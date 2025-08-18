"""src.core.storage.py."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from src.db.database import SessionLocal
from src.db.models import FetchJobResult


def store_results_unconditional(processed_data: Iterable[dict[str, Any]], *, job_id: str | None = None) -> int:
    """Zapisuje/aktualizuje wyniki BEZ sprawdzania wieku rekordu.

    Zwraca liczbę zapisanych/zmodyfikowanych rekordów.
    """
    saved = 0
    db: Session = SessionLocal()
    try:
        for d in processed_data:
            issue_key = d.get("key")
            if not issue_key:
                continue

            existing = db.query(FetchJobResult).filter(FetchJobResult.issue_key == issue_key).first()
            if existing is not None and existing.updated_at and existing.updated_at.tzinfo is None:
                existing.updated_at = existing.updated_at.replace(tzinfo=UTC)

            if existing:
                existing.data = d
                if job_id:
                    existing.job_id = job_id
                existing.updated_at = datetime.now(UTC)
                flag_modified(existing, "data")
                db.add(existing)
            else:
                db.add(FetchJobResult(job_id=job_id, issue_key=issue_key, data=d))
            saved += 1

        db.commit()
        return saved
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
