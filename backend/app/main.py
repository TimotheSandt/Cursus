"""Point d'entrée de l'API FastAPI."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.admin.questions import router as admin_questions_router
from app.admin.routes import router as admin_router
from app.ai.routes import router as settings_router
from app.ai.sharing_routes import router as ai_sharing_router
from app.assistant.routes import router as assistant_router
from app.auth.external_routes import router as external_login_router
from app.auth.routes import router as auth_router
from app.cards.routes import router as cards_router
from app.chat.routes import router as chat_router
from app.claude_app.routes import router as claude_router
from app.cloud import service as cloud
from app.cloud.routes import router as cloud_router
from app.coach.routes import router as coach_router
from app.config import get_settings
from app.courses.coauthor_routes import router as coauthor_router
from app.courses.routes import router as courses_router
from app.courses.saved_ideas import router as saved_ideas_router
from app.courses.sharing_routes import router as sharing_router
from app.culture import pairs, twins
from app.culture.editor_routes import router as culture_editor_router
from app.culture.routes import router as culture_router
from app.db import database_is_up, get_session_factory, get_sessionmaker
from app.documents.routes import router as documents_router
from app.exercises.routes import router as exercises_router
from app.friends.routes import router as friends_router
from app.learning.routes import router as learning_router
from app.profile.routes import router as profile_router
from app.rooms.routes import router as rooms_router
from app.usage import catalog
from app.usage.routes import router as usage_router
from app.workshop.routes import router as workshop_router

logger = logging.getLogger(__name__)


def _set_twins_aside() -> None:
    try:
        with get_sessionmaker()() as session:
            twins.set_aside(session)
            pairs.drop_unlikely(session)
    except SQLAlchemyError as exc:
        logger.warning("Questions en double pas cherchées au démarrage : %s", exc)


async def _reaper() -> None:
    """Toutes les minutes : supprime les instances OVH jetables oubliées (INS-04). L'API
    tourne avec un seul worker (tâches de fond en mémoire) : un seul ramasse-miettes."""
    while True:
        be = cloud.backend(get_settings())
        if be is not None:
            try:
                await cloud.reap(get_session_factory(), be)
            except Exception:  # noqa: BLE001 : le ramasse-miettes ne doit jamais s'arrêter
                logging.getLogger("cursus.cloud").exception("Ramasse-miettes")
        await asyncio.sleep(60)


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Questions en double mises de côté au démarrage ; tâches de fond : tarifs des IA à jour,
    ramasse-miettes des instances OVH (si elles sont activées)."""
    await asyncio.to_thread(_set_twins_aside)
    url = get_settings().ai_prices_url
    tasks: list[asyncio.Task[None]] = []
    if url:
        tasks.append(asyncio.create_task(catalog.keep_fresh(get_sessionmaker(), url)))
    if get_settings().cloud_provider != "off":
        tasks.append(asyncio.create_task(_reaper()))
    yield
    for task in tasks:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Cursus API", version="0.2.0", lifespan=lifespan)


def _allowed_origins() -> set[str]:
    """Origines autorisées, sans « / » final (un navigateur n'en envoie jamais)."""
    return {o.rstrip("/") for o in get_settings().cors_origins}


# Appelées par les apps d'IA ou leurs serveurs, avec un jeton et jamais le cookie du site : une page
# d'une autre origine n'y gagnerait rien.
TOKEN_ONLY_PATHS = frozenset({"/api/mcp", "/api/oauth/token", "/api/oauth/register"})


@app.middleware("http")
async def check_origin(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Défense contre les requêtes intersites (CSRF), en plus du cookie SameSite=Lax :
    une requête qui modifie des données et vient d'une autre origine est refusée."""
    origin = request.headers.get("origin")
    if (
        request.method not in ("GET", "HEAD", "OPTIONS")
        and request.url.path not in TOKEN_ONLY_PATHS
        and origin
        and origin.rstrip("/") not in _allowed_origins()
    ):
        return JSONResponse({"detail": "Origine non autorisée"}, status_code=403)
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(_allowed_origins()),
    allow_credentials=True,  # cookie de session (frontend de dev sur un autre port)
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth_router)
app.include_router(external_login_router)
app.include_router(admin_questions_router)
app.include_router(culture_editor_router)
app.include_router(admin_router)
app.include_router(settings_router)
app.include_router(courses_router)
app.include_router(sharing_router)
app.include_router(coauthor_router)
app.include_router(documents_router)
app.include_router(chat_router)
app.include_router(claude_router)
app.include_router(coach_router)
app.include_router(profile_router)
app.include_router(assistant_router)
app.include_router(usage_router)
app.include_router(ai_sharing_router)
app.include_router(learning_router)
app.include_router(culture_router)
app.include_router(rooms_router)
app.include_router(friends_router)
app.include_router(cards_router)
app.include_router(cloud_router)
app.include_router(workshop_router)
app.include_router(exercises_router)
app.include_router(saved_ideas_router)


class Health(BaseModel):
    status: str
    database: bool


@app.get("/api/health", response_model=Health)
def health() -> Health:
    """État de l'API et de la base de données."""
    return Health(status="ok", database=database_is_up())
