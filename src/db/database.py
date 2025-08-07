"""src.db.database.py."""

import os
from collections.abc import Generator

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.db.models import FetchJob, JobStatus  # noqa: F401

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")
if DATABASE_URL is None:
    r_err = "DATABASE_URL environment variable is not set"
    raise RuntimeError(r_err)

engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=3600)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """get_db."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
