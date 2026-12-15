"""SQLAlchemy engine/session setup.

Models are added incrementally per docs/System-Architecture.md phase 2 and
kept in step with Alembic migrations in backend/migrations/ and the local
bootstrap schema in database/schema.sql.
"""

from collections.abc import Iterator
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.config import get_settings

settings = get_settings()

_engine_kwargs: dict = {"pool_pre_ping": True}
if os.getenv("VERCEL"):
    # Serverless functions freeze between invocations; avoid holding idle pooled connections.
    _engine_kwargs["poolclass"] = NullPool

engine = create_engine(settings.normalized_database_url, **_engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
