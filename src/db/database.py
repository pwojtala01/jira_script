"""src.db.database.py."""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.db.models import FetchJob, JobStatus  # noqa: F401

DATABASE_URL = "postgresql://jira_user:jira_pass@localhost:5432/jira_analyzer"

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """get_db."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
