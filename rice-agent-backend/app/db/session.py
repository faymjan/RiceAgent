from __future__ import annotations

from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.base import Base

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None
_override_database_url: str | None = None


def ensure_sqlite_schema_target(engine: Engine, *, operation: str) -> None:
    """Keep metadata-driven schema creation away from the PostgreSQL runtime."""

    dialect_name = engine.dialect.name
    if dialect_name != "sqlite":
        raise RuntimeError(
            "RUNTIME_SCHEMA_MANAGED_BY_ALEMBIC: "
            f"{operation} is restricted to SQLite test/offline/disposable databases; "
            f"received dialect={dialect_name!r}"
        )


def _default_sqlite_url() -> str:
    path = Path(settings.rice_agent_sqlite_path)
    if path.parent:
        path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{path.as_posix()}"


def get_database_url() -> str:
    return _override_database_url or settings.rice_agent_database_url or _default_sqlite_url()


def get_engine() -> Engine:
    global _engine, _SessionLocal
    if _engine is not None:
        return _engine

    database_url = get_database_url()
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    _engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True, future=True)
    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, future=True)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    if _SessionLocal is None:
        get_engine()
    assert _SessionLocal is not None
    return _SessionLocal


def get_db() -> Generator[Session, None, None]:
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()


def init_db(engine: Engine | None = None) -> None:
    target_engine = engine or get_engine()
    ensure_sqlite_schema_target(target_engine, operation="Base.metadata.create_all")
    from app.db import models  # noqa: F401

    Base.metadata.create_all(bind=target_engine)


def configure_database_for_tests(database_url: str) -> Engine:
    global _override_database_url
    _override_database_url = database_url
    reset_engine()
    engine = get_engine()
    init_db(engine)
    return engine


def reset_engine() -> None:
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None
