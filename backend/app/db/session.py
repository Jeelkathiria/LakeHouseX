"""SQLAlchemy 2.x engine, connection pooling, and session lifecycle."""

from collections.abc import Generator
import logging
from typing import Optional

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.exceptions import DatabaseUnavailableError

logger = logging.getLogger(__name__)

_engine: Optional[Engine] = None
_session_factory: Optional[sessionmaker[Session]] = None


def create_db_engine(database_uri: Optional[str] = None) -> Engine:
    """Create a configured SQLAlchemy 2.x engine with connection pooling."""
    settings = get_settings()
    uri = database_uri or settings.sqlalchemy_database_uri
    if not uri:
        raise DatabaseUnavailableError(
            "Database connection is not configured. Set DATABASE_URL or POSTGRES_* settings."
        )

    engine_kwargs: dict[str, object] = {
        "pool_pre_ping": True,
        "echo": settings.db_echo,
    }
    if not uri.startswith("sqlite"):
        engine_kwargs.update(
            {
                "pool_size": settings.db_pool_size,
                "max_overflow": settings.db_max_overflow,
                "pool_timeout": settings.db_pool_timeout,
                "pool_recycle": settings.db_pool_recycle,
            }
        )

    return create_engine(uri, **engine_kwargs)


def get_engine() -> Engine:
    """Return singleton SQLAlchemy engine instance."""
    global _engine
    if _engine is None:
        _engine = create_db_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return singleton SQLAlchemy sessionmaker factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
            bind=get_engine(),
        )
    return _session_factory


def reset_db_state() -> None:
    """Dispose cached engine/session factory (useful for configuration reloads and tests)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped database session."""
    session_local = get_session_factory()
    db = session_local()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def check_database_connection(db: Session) -> tuple[bool, Optional[str]]:
    """Execute a lightweight database health query without leaking credentials."""
    try:
        db.execute(text("SELECT 1"))
        return True, None
    except SQLAlchemyError as exc:
        logger.warning("Database health check failed: %s", exc.__class__.__name__)
        return False, "PostgreSQL connection check failed."
