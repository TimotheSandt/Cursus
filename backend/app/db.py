"""Connexion à la base PostgreSQL."""

import logging
from collections.abc import Callable, Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """Dépendance FastAPI : une session par requête."""
    with get_sessionmaker()() as session:
        yield session


def database_is_up(engine: Engine | None = None) -> bool:
    """Renvoie True si la base répond à une requête simple."""
    try:
        with (engine or get_engine()).connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError as exc:
        logger.warning("Base de données injoignable : %s", exc)
        return False


def get_session_factory() -> Callable[[], Session]:
    """Dépendance FastAPI : de quoi ouvrir une session hors requête (tâches en arrière-plan)."""
    return get_sessionmaker()
