"""Routes du connecteur (Claude, Codex, Gemini… voir `apps.py`) : découverte et jetons OAuth,
serveur MCP, et ce que le site affiche (connexion, avancement, choix de l'IA qui écrit)."""

import base64
import binascii
import json
import logging
from datetime import datetime
from typing import Annotated, Any
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.routes import FactoryDep, SettingsDep, check_course_options
from app.auth.routes import UserDep
from app.claude_app import apps, oauth, tools, writing
from app.claude_app.desk import NAME, desk
from app.config import Settings
from app.courses import coauthors, jobs, saved_ideas, service
from app.courses.routes import OwnedCourseDep, SessionDep, course_out, prepare_reorient
from app.courses.schemas import CourseCreate, CourseOut, CourseReorient

logger = logging.getLogger("cursus.claude_app")
router = APIRouter()

# --- Découverte ----------------------------------------------------------------------------
# Adresses standard (RFC 9728, RFC 8414), et les mêmes sous /api pour un nginx d'avant.


@router.get("/.well-known/oauth-protected-resource/api/mcp")
@router.get("/api/oauth/resource")
def resource_metadata(settings: SettingsDep) -> dict[str, object]:
    return oauth.resource_metadata(settings)


@router.get("/.well-known/oauth-authorization-server/api/oauth")
@router.get("/api/oauth/.well-known/openid-configuration")
@router.get("/api/oauth/.well-known/oauth-authorization-server")
def server_metadata(settings: SettingsDep) -> dict[str, object]:
    return oauth.server_metadata(settings)


# --- Jetons --------------------------------------------------------------------------------


def _refused(exc: oauth.OAuthError) -> JSONResponse:
    return JSONResponse(
        {"error": exc.code, "error_description": exc.description},
        status_code=400,
        headers={"Cache-Control": "no-store"},
    )


class RegisterIn(BaseModel):
    redirect_uris: list[str] = Field(max_length=apps.MAX_URIS)
    client_name: str | None = None
    token_endpoint_auth_method: str | None = None


@router.post("/api/oauth/register", status_code=201)
def register(body: RegisterIn, settings: SettingsDep) -> Response:
    """Enregistrement dynamique : rien n'est gardé, tout tient dans le `client_id` signé. Une
    adresse de retour que Cursus ne sert pas est laissée de côté (RFC 7591, 3.2.1)."""
    uris = [u for u in body.redirect_uris if apps.redirect_ok(u)]
    if not uris:
        return _refused(
            oauth.OAuthError(
                "invalid_redirect_uri", "Adresse de retour refusée : https ou localhost seulement."
            )
        )
    asked = body.token_endpoint_auth_method
    method = asked if asked in oauth.AUTH_METHODS else "none"
    client_id, secret = apps.register(settings, body.client_name, uris, method != "none")
    out: dict[str, object] = {
        "client_id": client_id,
        "client_name": body.client_name or "App",
        "redirect_uris": uris,
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": method,
        "scope": oauth.SCOPE,
    }
    if secret is not None:
        out |= {"client_secret": secret, "client_secret_expires_at": 0}
    return JSONResponse(out, status_code=201, headers={"Cache-Control": "no-store"})


class AppOut(BaseModel):
    """App qui demande l'accès, pour la page d'accord."""

    kind: apps.Kind
    name: str
    claims: str | None


@router.get("/api/oauth/app", response_model=AppOut)
def asking_app(client_id: str, redirect_uri: str, _: UserDep, settings: SettingsDep) -> AppOut:
    app = apps.identify(settings, client_id, redirect_uri)
    if app is None:
        raise HTTPException(status_code=404, detail=oauth.UNKNOWN_APP)
    return AppOut(kind=app.kind, name=apps.short(app.name), claims=app.claims)


class RedirectOut(BaseModel):
    redirect_to: str


@router.post("/api/oauth/authorize", response_model=RedirectOut)
def authorize(body: oauth.AuthorizeIn, user: UserDep, settings: SettingsDep) -> RedirectOut:
    """Accord (ou refus) donné par l'élève connecté, sur la page /connexion-app."""
    try:
        return RedirectOut(redirect_to=oauth.authorize(settings, user, body))
    except oauth.OAuthError as exc:
        raise HTTPException(status_code=400, detail=exc.description) from exc


def _credentials(request: Request, client_id: str, secret: str) -> tuple[str, str]:
    """Identité de l'app : dans le formulaire ou dans l'en-tête Basic (RFC 6749, 2.3.1)."""
    kind, _, value = request.headers.get("authorization", "").partition(" ")
    if kind.lower() != "basic":
        return client_id, secret
    try:
        user, _, password = base64.b64decode(value, validate=True).decode().partition(":")
    except (binascii.Error, UnicodeDecodeError) as exc:
        raise oauth.OAuthError("invalid_client", "En-tête Authorization illisible.") from exc
    return unquote(user), unquote(password)


@router.post("/api/oauth/token")
def token(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    grant_type: Annotated[str, Form()],
    code: Annotated[str, Form()] = "",
    code_verifier: Annotated[str, Form()] = "",
    redirect_uri: Annotated[str, Form()] = "",
    client_id: Annotated[str, Form()] = "",
    client_secret: Annotated[str, Form()] = "",
    refresh_token: Annotated[str, Form()] = "",
) -> Response:
    try:
        client_id, secret = _credentials(request, client_id, client_secret)
        # Claude renouvelle parfois sans se nommer : son jeton suffit, comme avant.
        if client_id or grant_type == "authorization_code":
            oauth.check_client(settings, client_id, secret)
        if grant_type == "authorization_code":
            out = oauth.exchange_code(session, code, code_verifier, redirect_uri, client_id)
        elif grant_type == "refresh_token":
            out = oauth.refresh(session, refresh_token)
        else:
            raise oauth.OAuthError("unsupported_grant_type", "Type de demande inconnu.")
    except oauth.OAuthError as exc:
        return _refused(exc)
    return JSONResponse(out, headers={"Cache-Control": "no-store"})


# --- Serveur MCP (Streamable HTTP, sans session : une réponse JSON par demande) -------------

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26")


def _bearer(request: Request) -> str | None:
    kind, _, value = request.headers.get("authorization", "").partition(" ")
    return value.strip() if kind.lower() == "bearer" and value.strip() else None


def _caller(
    request: Request, session: SessionDep, settings: SettingsDep, factory: FactoryDep
) -> tools.Caller:
    """Compte de l'app (jeton du connecteur, jamais le cookie du site), sinon 401 avec
    l'adresse où se connecter."""
    sent = _bearer(request)
    found = oauth.user_for_access(session, sent) if sent else None
    if found is None:
        pointer = f"{oauth.issuer(settings)}/resource"
        error = ', error="invalid_token"' if sent else ""
        raise HTTPException(
            status_code=401,
            detail="Connexion requise",
            headers={
                "WWW-Authenticate": f'Bearer resource_metadata="{pointer}", '
                f'scope="{oauth.SCOPE}"{error}'
            },
        )
    caller = tools.Caller(factory, settings, found[0].id, apps.short(found[1]))
    # Un outil peut attendre une consigne : la connexion à la base est rendue tout de suite.
    session.close()
    return caller


CallerDep = Annotated[tools.Caller, Depends(_caller)]


def _result(id_: Any, result: dict[str, Any]) -> JSONResponse:
    return JSONResponse({"jsonrpc": "2.0", "id": id_, "result": result})


def _error(id_: Any, code: int, message: str, status: int = 200) -> JSONResponse:
    return JSONResponse(
        {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}},
        status_code=status,
    )


@router.post("/api/mcp")
async def mcp(request: Request, caller: CallerDep) -> Response:
    try:
        message = json.loads(await request.body())
    except ValueError:
        return _error(None, -32700, "JSON illisible", 400)
    if not isinstance(message, dict) or not isinstance(message.get("method"), str):
        if isinstance(message, dict) and ("result" in message or "error" in message):
            return Response(status_code=202)
        return _error(None, -32600, "Demande invalide", 400)
    method, id_ = message["method"], message.get("id")
    if id_ is None:
        return Response(status_code=202)  # notification : rien à répondre
    raw = message.get("params")
    params: dict[str, Any] = raw if isinstance(raw, dict) else {}
    if method == "initialize":
        asked = params.get("protocolVersion")
        return _result(
            id_,
            {
                "protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0],
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "cursus", "title": "Cursus", "version": "1.0.0"},
                "instructions": tools.INSTRUCTIONS,
            },
        )
    if method == "ping":
        return _result(id_, {})
    if method == "tools/list":
        return _result(id_, {"tools": [t.spec() for t in tools.TOOLS.values()]})
    if method == "tools/call":
        arguments = params.get("arguments")
        try:
            text, failed = (
                await tools.call(
                    caller,
                    str(params.get("name")),
                    arguments if isinstance(arguments, dict) else {},
                ),
                False,
            )
        except tools.ToolError as exc:
            text, failed = str(exc), True
        except Exception:
            logger.exception("Outil %s (compte %s)", params.get("name"), caller.user_id)
            text, failed = "Erreur interne de Cursus : réessaie dans un moment.", True
        return _result(id_, {"content": [{"type": "text", "text": text}], "isError": failed})
    return _error(id_, -32601, f"Méthode inconnue : {method}")


@router.head("/api/mcp")
@router.get("/api/mcp")
@router.delete("/api/mcp")
def mcp_no_stream(_: CallerDep) -> Response:
    """Pas de flux ouvert par le serveur ni de session à fermer (facultatifs dans la norme)."""
    return Response(status_code=405, headers={"Allow": "POST"})


# --- Site ----------------------------------------------------------------------------------


class GrantOut(BaseModel):
    client: str
    created_at: datetime
    last_used_at: datetime


class ConnectorOut(BaseModel):
    # Adresse à coller dans l'app.
    url: str
    # Apps connectées à ce compte (vide : pas encore connecté).
    connections: list[GrantOut]


class WritingOut(ConnectorOut):
    """Où en est l'écriture d'un cours par l'app de l'élève."""

    running: bool
    # App qui écrit (« Claude », « Codex »…) ; None si rien ne tourne.
    app: str | None
    activity: str | None
    written: list[str]
    wanted: int


def _connector(session: Session, settings: Settings, user_id: int) -> ConnectorOut:
    return ConnectorOut(
        url=oauth.mcp_url(settings),
        connections=[
            GrantOut(client=g.client, created_at=g.created_at, last_used_at=g.last_used_at)
            for g in oauth.grants(session, user_id)
        ],
    )


@router.get("/api/claude", response_model=ConnectorOut)
def connector(user: UserDep, session: SessionDep, settings: SettingsDep) -> ConnectorOut:
    return _connector(session, settings, user.id)


@router.delete("/api/claude", response_model=ConnectorOut)
def disconnect(user: UserDep, session: SessionDep, settings: SettingsDep) -> ConnectorOut:
    """Coupe l'accès de toutes les apps à ce compte."""
    oauth.disconnect(session, user.id)
    return _connector(session, settings, user.id)


@router.post("/api/claude/courses", response_model=CourseOut, status_code=201)
def create_course(
    body: CourseCreate, user: UserDep, session: SessionDep, settings: SettingsDep
) -> CourseOut:
    """Crée un cours à écrire depuis l'app d'IA de l'élève : rien n'est lancé ici, et aucune IA
    n'est nécessaire dans Réglages."""
    options = (
        check_course_options(body.ai_options, session, settings, user) if body.ai_options else {}
    )
    level, end = service.level_bounds(body.format, body.level, body.level_end)
    try:
        course = service.new_course(
            session,
            NAME,
            user.id,
            body.topic.strip(),
            level,
            end,
            body.document_ids,
            body.generate_all,
            body.use_papers,
            body.brief,
            {**options, "claude_app": True},
            body.format,
            body.level_auto,
        )
    except LookupError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    course.status = writing.WAITING
    saved_ideas.forget_topic(session, user.id, course.topic)
    session.commit()
    return course_out(session, course, user)


@router.post("/api/courses/{course_id}/claude/reorient", response_model=CourseOut)
def reorient_course(
    body: CourseReorient, course: OwnedCourseDep, user: UserDep, session: SessionDep
) -> CourseOut:
    """Régénérer un cours écrit par l'app de l'élève : le nouveau plan l'attend."""
    if not service.is_claude(course):
        raise HTTPException(status_code=409, detail="Ce cours n'est pas confié à ton app.")
    prepare_reorient(session, course, user, body)
    course.status = writing.WAITING
    session.commit()
    return course_out(session, course, user)


@router.get("/api/courses/{course_id}/claude", response_model=WritingOut)
def writing_state(
    course: OwnedCourseDep, user: UserDep, session: SessionDep, settings: SettingsDep
) -> WritingOut:
    seat = desk.of(user.id, course.id)
    running = seat is not None and not seat.done
    return WritingOut(
        **_connector(session, settings, user.id).model_dump(),
        running=running,
        app=seat.app if seat is not None and running else None,
        activity=seat.doing if seat is not None and running else None,
        written=seat.written if seat is not None else [],
        wanted=seat.wanted if seat is not None else 0,
    )


class WriterIn(BaseModel):
    # True : l'app de l'élève écrit la suite ; False : les IA de Réglages.
    claude_app: bool


@router.put("/api/courses/{course_id}/claude", response_model=CourseOut)
def choose_writer(
    body: WriterIn, course: OwnedCourseDep, user: UserDep, session: SessionDep
) -> CourseOut:
    """Change qui écrit la suite du cours. Ce qui est déjà écrit ne change pas."""
    if course.id in jobs.jobs.courses:
        raise HTTPException(
            status_code=409, detail="Une écriture est en cours : attends sa fin ou arrête-la."
        )
    if body.claude_app and coauthors.has_authors(session, course):
        # Un abonnement ne sert que son titulaire : pas de cours à plusieurs dans une app.
        raise HTTPException(
            status_code=409,
            detail="Ce cours a des co-auteurs (ou des invitations) : il s'écrit avec vos IA.",
        )
    writing.set_claude(course, body.claude_app)
    if body.claude_app and course.status != "ready":
        course.status = writing.WAITING
    elif not body.claude_app and course.status == writing.WAITING:
        course.status = "failed"
        course.error = "le plan n'est pas encore écrit"
    session.commit()
    return course_out(session, course, user)


@router.post("/api/courses/{course_id}/claude/stop", response_model=CourseOut)
async def stop_writing(course: OwnedCourseDep, user: UserDep, session: SessionDep) -> CourseOut:
    # async : l'arrêt doit se faire dans la boucle où tourne l'écriture.
    seat = desk.of(user.id, course.id)
    if seat is not None and not seat.done:
        seat.stop()
    return course_out(session, course, user)
