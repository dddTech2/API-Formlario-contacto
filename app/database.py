from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from app.config import get_settings

Base = declarative_base()


def _connect_args(url: str) -> dict:
    if url.startswith('sqlite'):
        return {'check_same_thread': False}
    return {}


def make_engine(url: str | None = None):
    database_url = url or get_settings().database_url
    return create_engine(
        database_url,
        connect_args=_connect_args(database_url),
        future=True,
    )


def make_session_factory(engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def init_schema(engine) -> None:
    import app.models  # noqa: F401  ensure models registered
    Base.metadata.create_all(bind=engine)
