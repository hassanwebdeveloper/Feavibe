from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session

from app.core.config import settings


class Base(DeclarativeBase):
    pass


engine = create_engine(
    settings.sqlite_url,
    connect_args={"check_same_thread": False},
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    """Create all tables. Import models so they register with Base.metadata."""
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _migrate_feature_columns()


def _migrate_feature_columns() -> None:
    """Add new Feature columns to existing SQLite databases."""
    from sqlalchemy import inspect, text

    insp = inspect(engine)
    if "features" not in insp.get_table_names():
        return
    existing = {c["name"] for c in insp.get_columns("features")}
    alters: list[str] = []
    if "business_flow_steps" not in existing:
        alters.append("ALTER TABLE features ADD COLUMN business_flow_steps JSON")
    if "database_details" not in existing:
        alters.append("ALTER TABLE features ADD COLUMN database_details JSON")
    if "frontend_items" not in existing:
        alters.append("ALTER TABLE features ADD COLUMN frontend_items JSON")
    if "parent_id" not in existing:
        alters.append("ALTER TABLE features ADD COLUMN parent_id INTEGER REFERENCES features(id)")
    if "drill_status" not in existing:
        alters.append("ALTER TABLE features ADD COLUMN drill_status VARCHAR(24) DEFAULT 'pending'")
    if not alters:
        return
    with engine.begin() as conn:
        for stmt in alters:
            conn.execute(text(stmt))


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a scoped session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Standalone session context manager for background workers."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
