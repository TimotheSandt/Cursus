"""Routes de la connexion avec un service extérieur (voir external.py)."""

from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from app.auth import external, service
from app.auth.external import Flow, Kind, LoginRefused, Pending
from app.auth.routes import (
    COOKIE,
    SessionDep,
    SettingsDep,
    UserDep,
    current_user,
    set_session_cookie,
)
from app.claude_app.oauth import web_url
from app.config import Settings

router = APIRouter(prefix="/api/auth/external")

FLOW_COOKIE = "cursus_service"
PENDING_COOKIE = "cursus_a_relier"
_PATH = "/api/auth/external"

REFUSED = {
    "autre-compte": "Ce compte sert déjà à un autre compte Cursus.",
    "deja-relie": "Un autre compte de ce service est déjà relié : retire-le d'abord.",
}


class StartIn(BaseModel):
    next: str = Field(default="/", max_length=external.MAX_NEXT)
    # Vrai : relier au compte connecté (Réglages) ; faux : se connecter.
    link: bool = False


class StartOut(BaseModel):
    url: str


class PendingOut(BaseModel):
    kind: Kind
    label: str
    email: str
    next: str


class LinkedOut(BaseModel):
    kind: Kind
    label: str
    # Faux : l'administrateur a retiré ce service, il ne sert plus à se connecter.
    available: bool
    # E-mail chez le service ; None : pas relié.
    email: str | None
    can_detach: bool


def _set_cookie(response: Response, settings: Settings, name: str, value: str, ttl: int) -> None:
    response.set_cookie(
        name,
        value,
        max_age=ttl,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",  # envoyé au retour du service, qui est une navigation
        path=_PATH,
    )


@router.post("/{kind}/start", response_model=StartOut)
def start(
    kind: Kind,
    body: StartIn,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> StartOut:
    """Prépare la connexion et donne l'adresse du service. En POST, pour qu'un autre site ne
    puisse pas la lancer (contrôle d'origine de main.py)."""
    user = current_user(request, session) if body.link else None
    begun = external.begin(session, settings, kind, body.next, user.id if user else None)
    if begun is None:
        raise HTTPException(status_code=404, detail="Ce service n'est pas configuré.")
    url, flow = begun
    _set_cookie(response, settings, FLOW_COOKIE, external.seal(settings, flow), external.FLOW_TTL)
    return StartOut(url=url)


@router.get("/{kind}/callback")
def callback(
    kind: Kind,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> Response:
    """Retour du service : toujours une redirection vers une page du site."""
    flow = external.unseal(settings, Flow, request.cookies.get(FLOW_COOKIE))
    if flow is not None and (flow.kind != kind or flow.state != state):
        flow = None
    response = _finish(kind, flow, request, session, settings, code, error)
    response.delete_cookie(FLOW_COOKIE, path=_PATH)
    response.headers["Cache-Control"] = "no-store"
    return response


def _finish(
    kind: Kind,
    flow: Flow | None,
    request: Request,
    session: SessionDep,
    settings: Settings,
    code: str | None,
    error: str | None,
) -> Response:
    def go(path: str) -> RedirectResponse:
        return RedirectResponse(web_url(settings) + path, status_code=303)

    linking = flow is not None and flow.user_id is not None
    try:
        if flow is None:
            raise LoginRefused("expire")
        if error or not code:
            raise LoginRefused("annule" if error == "access_denied" else "echec")
        if linking:
            token = request.cookies.get(COOKIE)
            user = service.user_for_token(session, token) if token else None
            if user is None or user.id != flow.user_id:
                raise LoginRefused("expire")
            external.attach(session, user, kind, external.identify(session, settings, flow, code))
            return go("/settings#connexion")
        found = external.sign_in(
            session, settings, flow, external.identify(session, settings, flow, code)
        )
    except LoginRefused as exc:
        query: dict[str, str] = {"service": kind, "erreur": exc.reason}
        if linking:
            return go(f"/settings?{urlencode(query)}#connexion")
        if flow is not None:
            query["next"] = flow.next
        return go(f"/login?{urlencode(query)}")
    if isinstance(found, Pending):
        response = go(f"/login?{urlencode({'relier': kind, 'next': found.next})}")
        sealed = external.seal(settings, found)
        _set_cookie(response, settings, PENDING_COOKIE, sealed, external.PENDING_TTL)
        return response
    # Jamais venu : compte tout neuf, on lui montre d'abord les réglages d'IA (comme LoginView).
    new = found.last_seen_at is None
    response = go("/settings?welcome=1" if new and flow.next == "/" else flow.next)
    set_session_cookie(response, settings, service.open_session(session, settings, found))
    return response


@router.get("/pending", response_model=PendingOut)
def pending(request: Request, settings: SettingsDep) -> PendingOut:
    """Service à relier au compte qui a le même e-mail, une fois connecté à ce compte."""
    found = external.unseal(settings, Pending, request.cookies.get(PENDING_COOKIE))
    if found is None:
        raise HTTPException(status_code=404, detail="Rien à relier : recommence la connexion.")
    label = external.SERVICES[found.kind].label
    return PendingOut(kind=found.kind, label=label, email=found.email, next=found.next)


@router.post("/attach", status_code=204)
def attach(user: UserDep, request: Request, session: SessionDep, settings: SettingsDep) -> Response:
    """Relie le service en attente au compte qui vient de se connecter avec son mot de passe."""
    found = external.unseal(settings, Pending, request.cookies.get(PENDING_COOKIE))
    if found is None or found.email != user.email:
        raise HTTPException(status_code=409, detail="Rien à relier à ce compte.")
    try:
        external.attach(session, user, found.kind, external.Identity(found.subject, found.email))
    except LoginRefused as exc:
        raise HTTPException(status_code=409, detail=REFUSED[exc.reason]) from exc
    response = Response(status_code=204)
    response.delete_cookie(PENDING_COOKIE, path=_PATH)
    return response


@router.get("", response_model=list[LinkedOut])
def linked(user: UserDep, session: SessionDep, settings: SettingsDep) -> list[LinkedOut]:
    """Services configurés, et ceux déjà reliés à ce compte."""
    mine = external.identities(session, user)
    usable = external.available(session, settings)
    return [
        LinkedOut(
            kind=kind,
            label=info.label,
            available=kind in usable,
            email=mine[kind].email if kind in mine else None,
            can_detach=kind in mine and external.can_detach(session, settings, user, kind),
        )
        for kind, info in external.SERVICES.items()
        if kind in usable or kind in mine
    ]


@router.delete("/{kind}", status_code=204)
def detach(kind: Kind, user: UserDep, session: SessionDep, settings: SettingsDep) -> Response:
    row = external.identities(session, user).get(kind)
    if row is None:
        raise HTTPException(status_code=404, detail="Ce service n'est pas relié.")
    if not external.can_detach(session, settings, user, kind):
        raise HTTPException(
            status_code=409,
            detail="C'est ton seul moyen de te connecter : choisis d'abord un mot de passe.",
        )
    session.delete(row)
    session.commit()
    return Response(status_code=204)


class ProviderOut(BaseModel):
    kind: Kind
    label: str


class OptionsOut(BaseModel):
    providers: list[ProviderOut]


options_router = APIRouter(prefix="/api/auth")


@options_router.get("/options", response_model=OptionsOut)
def options(session: SessionDep, settings: SettingsDep) -> OptionsOut:
    return OptionsOut(
        providers=[
            ProviderOut(kind=kind, label=external.SERVICES[kind].label)
            for kind in external.available(session, settings)
        ]
    )
