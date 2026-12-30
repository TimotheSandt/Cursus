"""IA de secours classées (AIP-17) : quand l'IA d'un rôle échoue, on essaie les IA placées
plus bas dans la liste du compte, puis plus haut si le compte l'autorise."""

import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.ai import routes as ai_routes
from app.ai.base import AIError
from app.ai.fallback import FallbackProvider, fallback_order
from app.ai.roles import LabeledProvider
from app.config import Settings
from app.main import app
from app.models import User
from tests.conftest import FakeProvider
from tests.test_ai_roles import add

RANKING = ["opus", "sonnet", "argon", "gemini-3", "gpt-oss"]


def test_order_goes_down_then_up_only_if_allowed() -> None:
    # Exemple de Timothe : la revue est sur Argon et Argon ne répond pas.
    assert fallback_order(RANKING, "argon", allow_up=False) == ["gemini-3", "gpt-oss"]
    assert fallback_order(RANKING, "argon", allow_up=True) == [
        "gemini-3",
        "gpt-oss",
        "sonnet",
        "opus",
    ]
    # Tout en bas : rien plus bas, on ne remonte que si c'est autorisé.
    assert fallback_order(RANKING, "gpt-oss", allow_up=False) == []
    assert fallback_order(RANKING, "gpt-oss", allow_up=True)[0] == "gemini-3"
    # IA absente de la liste : toute la liste, de haut en bas.
    assert fallback_order(RANKING, "autre", allow_up=False) == RANKING


class Down(FakeProvider):
    """Fournisseur en panne."""

    def __init__(self, message: str = "indisponible") -> None:
        super().__init__()
        self.message = message
        self.calls = 0

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        self.calls += 1
        raise AIError(self.message)


def labeled(inner: Any, label: str) -> LabeledProvider:
    return LabeledProvider(inner, label)


def test_fallback_uses_next_ai_and_takes_its_name() -> None:
    argon = Down()
    gemini = Down()
    gpt = FakeProvider([{"ok": 1}, {"ok": 2}])
    built: list[str] = []

    def make(provider: Any, label: str) -> Callable[[], LabeledProvider]:
        def build() -> LabeledProvider:
            built.append(label)
            return labeled(provider, label)

        return build

    ai = FallbackProvider(
        labeled(argon, "Gemini · argon"),
        [
            ("Gemini · 3", make(gemini, "Gemini · 3")),
            ("Groq · gpt-oss", make(gpt, "Groq · gpt-oss")),
        ],
    )
    assert ai.label == "Gemini · argon"
    assert asyncio.run(ai.complete_json("s", "p", {})) == {"ok": 1}
    assert ai.label == "Groq · gpt-oss"  # la leçon portera le nom de l'IA qui a écrit
    # Appel suivant : l'IA qui a répondu d'abord, sans redemander aux IA en panne.
    assert asyncio.run(ai.complete_json("s", "p", {})) == {"ok": 2}
    assert argon.calls == 1 and gemini.calls == 1
    assert built == ["Gemini · 3", "Groq · gpt-oss"]  # IA de secours construites au besoin


def test_role_ai_is_tried_again_after_a_while(monkeypatch: pytest.MonkeyPatch) -> None:
    """Une panne passagère ne laisse pas toute une génération à l'IA de secours."""
    from app.ai import fallback

    now = [1000.0]
    monkeypatch.setattr("app.ai.fallback.time.monotonic", lambda: now[0])
    flaky = FakeProvider([{"retour": True}])
    calls = {"n": 0}

    class Flaky(FakeProvider):
        async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
            calls["n"] += 1
            if calls["n"] == 1:
                raise AIError("limite de débit")
            return await flaky.complete_json(system, prompt, schema)

    backup = FakeProvider([{"secours": 1}, {"secours": 2}])
    ai = FallbackProvider(labeled(Flaky(), "A · a"), [("B · b", lambda: labeled(backup, "B · b"))])
    assert asyncio.run(ai.complete_json("s", "p", {})) == {"secours": 1}
    now[0] += 10
    assert asyncio.run(ai.complete_json("s", "p", {})) == {"secours": 2}  # A pas redemandée
    assert calls["n"] == 1
    now[0] += fallback.RETRY_PRIMARY_AFTER
    assert asyncio.run(ai.complete_json("s", "p", {})) == {"retour": True}
    assert ai.label == "A · a"


def test_fallback_reports_every_failure() -> None:
    ai = FallbackProvider(
        labeled(Down("quota"), "A · a"), [("B · b", lambda: labeled(Down("clé"), "B · b"))]
    )
    with pytest.raises(AIError) as err:
        asyncio.run(ai.complete_json("s", "p", {}))
    assert "A · a : quota" in str(err.value) and "B · b : clé" in str(err.value)


def test_unbuildable_backup_is_skipped() -> None:
    def broken() -> LabeledProvider:
        raise AIError("configuration incomplète")

    ok = FakeProvider([{"ok": True}])
    ai = FallbackProvider(
        labeled(Down(), "A · a"), [("B · b", broken), ("C · c", lambda: labeled(ok, "C · c"))]
    )
    assert asyncio.run(ai.complete_json("s", "p", {})) == {"ok": True}
    assert ai.label == "C · c"


# --- Réglages ------------------------------------------------------------------------------


def test_default_list_then_ranked_list(client: TestClient) -> None:
    claude = add(client, "anthropic", model="claude-sonnet-5-5", secret="k1")
    gemini = add(client, "gemini", model="gemini-4-argon", secret="k2")
    data = client.get("/api/settings").json()
    # Par défaut : le modèle de base de chaque connexion, dans l'ordre des connexions.
    assert [(f["connection_id"], f["model"]) for f in data["fallbacks"]] == [
        (claude, "claude-sonnet-5-5"),
        (gemini, "gemini-4-argon"),
    ]
    assert data["fallback_custom"] is False
    assert data["fallback_enabled"] is True and data["fallback_up"] is False

    # Classement : un autre modèle de la même connexion, doublons retirés.
    out = client.put(
        "/api/settings/fallbacks",
        json={
            "entries": [
                {"connection_id": claude, "model": "claude-opus-5-5"},
                {"connection_id": claude},
                {"connection_id": gemini},
                {"connection_id": gemini, "model": "gemini-3.6-flash"},
                {"connection_id": claude, "model": "claude-opus-5-5"},
            ],
            "allow_up": True,
        },
    )
    assert out.status_code == 200, out.text
    data = out.json()
    assert [f["label"] for f in data["fallbacks"]] == [
        "Claude (clé API Anthropic) · claude-opus-5-5",
        "Claude (clé API Anthropic) · claude-sonnet-5-5",
        "Gemini · gemini-4-argon",
        "Gemini · gemini-3.6-flash",
    ]
    assert data["fallback_custom"] is True and data["fallback_up"] is True

    # Nouvelle connexion : ajoutée en bas de la liste classée.
    openai = add(client, "openai", model="gpt-6-luna", secret="k3")
    data = client.get("/api/settings").json()
    assert (data["fallbacks"][-1]["connection_id"], data["fallbacks"][-1]["model"]) == (
        openai,
        "gpt-6-luna",
    )
    # Connexion supprimée : ses lignes disparaissent avec elle.
    data = client.delete(f"/api/settings/connections/{claude}").json()
    assert [f["connection_id"] for f in data["fallbacks"]] == [gemini, gemini, openai]

    # Liste vide : retour à la liste par défaut.
    data = client.put("/api/settings/fallbacks", json={"entries": []}).json()
    assert data["fallback_custom"] is False and len(data["fallbacks"]) == 2


def test_fallback_list_is_per_account(
    client: TestClient, new_client: Callable[[str], TestClient]
) -> None:
    mine = add(client, "anthropic", model="m", secret="k1")
    other = new_client("autre@example.com")
    theirs = add(other, "anthropic", model="m", secret="k2")
    # Une connexion d'un autre compte ne peut pas entrer dans ma liste.
    refused = client.put("/api/settings/fallbacks", json={"entries": [{"connection_id": theirs}]})
    assert refused.status_code == 422
    client.put("/api/settings/fallbacks", json={"entries": [{"connection_id": mine}]})
    assert other.get("/api/settings").json()["fallback_custom"] is False
    assert other.put("/api/settings/fallbacks", json={}).status_code == 200
    assert client.get("/api/settings").json()["fallback_custom"] is True


def _account_ai(session_factory: sessionmaker[Session], settings: Settings) -> Any:
    with session_factory() as session:
        user = session.query(User).one()
        ai = ai_routes._ai_set(session, settings, user)
        session.rollback()
    return ai


def test_roles_get_their_backups_in_ranked_order(
    client: TestClient, session_factory: sessionmaker[Session], settings: Settings
) -> None:
    """Exemple de Timothe : opus, sonnet, argon, gemini 3, gpt oss ; la revue sur Argon."""
    claude = add(client, "anthropic", model="claude-opus-5-5", secret="k1")
    gemini = add(client, "gemini", model="gemini-4-argon", secret="k2")
    groq = add(
        client,
        "openai_compatible",
        label="Groq",
        model="gpt-oss",
        base_url="https://api.groq.com/openai/v1",
    )
    client.put(
        "/api/settings/roles",
        json={"main": {"connection_id": claude}, "review": {"connection_id": gemini}},
    )
    entries = [
        {"connection_id": claude, "model": "claude-opus-5-5"},
        {"connection_id": claude, "model": "claude-sonnet-5-5"},
        {"connection_id": gemini, "model": "gemini-4-argon"},
        {"connection_id": gemini, "model": "gemini-3.6-flash"},
        {"connection_id": groq, "model": "gpt-oss"},
    ]
    client.put("/api/settings/fallbacks", json={"entries": entries})
    app.dependency_overrides.pop(ai_routes.get_provider)

    ai = _account_ai(session_factory, settings)
    assert isinstance(ai.review, FallbackProvider)
    assert ai.review.backup_labels == ["Gemini · gemini-3.6-flash", "Groq · gpt-oss"]
    # L'IA principale est en haut : tout le reste est plus bas.
    assert ai.main.backup_labels[0] == "Claude (clé API Anthropic) · claude-sonnet-5-5"

    client.put("/api/settings/fallbacks", json={"entries": entries, "allow_up": True})
    ai = _account_ai(session_factory, settings)
    assert ai.review.backup_labels == [
        "Gemini · gemini-3.6-flash",
        "Groq · gpt-oss",
        "Claude (clé API Anthropic) · claude-sonnet-5-5",
        "Claude (clé API Anthropic) · claude-opus-5-5",
    ]

    # Secours coupé : chaque rôle n'a que son IA.
    client.put("/api/settings/fallbacks", json={"entries": entries, "enabled": False})
    ai = _account_ai(session_factory, settings)
    assert not isinstance(ai.review, FallbackProvider)
    assert not isinstance(ai.main, FallbackProvider)


def test_course_advanced_options_also_get_backups(
    client: TestClient, session_factory: sessionmaker[Session], settings: Settings
) -> None:
    claude = add(client, "anthropic", model="claude-opus-5-5", secret="k1")
    gemini = add(client, "gemini", model="gemini-4-argon", secret="k2")
    app.dependency_overrides.pop(ai_routes.get_provider)
    with session_factory() as session:
        user = session.query(User).one()
        account = ai_routes._ai_set(session, settings, user)
        assert account is not None
        stored: dict[str, object] = {
            "review": {"connection_id": claude, "model": "claude-sonnet-5-5"}
        }
        ai = ai_routes.course_ai(account, stored, session, settings, user)
        session.rollback()
    assert isinstance(ai.review, FallbackProvider)
    # Sonnet n'est pas dans la liste par défaut : toute la liste est essayée, dans l'ordre.
    assert ai.review.backup_labels == [
        "Claude (clé API Anthropic) · claude-opus-5-5",
        "Gemini · gemini-4-argon",
    ]
    assert gemini


class Seeing(FakeProvider):
    """Fournisseur qui lit les images."""

    vision = True

    async def complete_json_images(
        self, system: str, prompt: str, schema: dict[str, Any], images: Any
    ) -> Any:
        self.prompts.append(prompt)
        return self.responses.pop(0)


class DownSeeing(Down):
    vision = True

    async def complete_json_images(
        self, system: str, prompt: str, schema: dict[str, Any], images: Any
    ) -> Any:
        self.calls += 1
        raise AIError("indisponible")


def test_images_also_fall_back_to_an_ai_that_sees_them() -> None:
    """Correction d'une question avec image : l'IA du rôle en panne, une IA de secours qui lit
    les images prend la main ; une IA sans vision est sautée."""
    from app.ai.base import Image, sees_images

    blind = FakeProvider([{"aveugle": True}])
    seeing = Seeing([{"vu": True}])
    ai = FallbackProvider(
        labeled(DownSeeing(), "A · a"),
        [("B · b", lambda: labeled(blind, "B · b")), ("C · c", lambda: labeled(seeing, "C · c"))],
    )
    assert sees_images(ai)
    image = Image(b"x", "image/png")
    assert asyncio.run(ai.complete_json_images("s", "p", {}, [image])) == {"vu": True}
    assert ai.label == "C · c" and blind.prompts == []


def test_chain_sees_images_if_a_backup_does() -> None:
    from app.ai.base import sees_images

    ai = FallbackProvider(
        labeled(FakeProvider(), "A · a"), [("B · b", lambda: labeled(Seeing(), "B · b"))]
    )
    assert sees_images(ai)
    blind = FallbackProvider(
        labeled(FakeProvider(), "A · a"), [("B · b", lambda: labeled(FakeProvider(), "B · b"))]
    )
    assert not sees_images(blind)


def test_blind_role_ai_is_skipped_for_images_without_counting_as_down() -> None:
    """IA du rôle sans vision mais en état de marche : un appel avec images part vers l'IA qui
    lit les images, puis les appels texte reviennent tout de suite à l'IA du rôle."""
    from app.ai.base import Image

    primary = FakeProvider([{"texte": True}])
    seeing = Seeing([{"vu": True}])
    ai = FallbackProvider(labeled(primary, "A · a"), [("B · b", lambda: labeled(seeing, "B · b"))])
    assert asyncio.run(ai.complete_json_images("s", "p", {}, [Image(b"x", "image/png")])) == {
        "vu": True
    }
    assert ai.label == "B · b"
    assert asyncio.run(ai.complete_json("s", "p", {})) == {"texte": True}
    assert ai.label == "A · a"


def test_no_ai_sees_images() -> None:
    from app.ai.base import Image

    ai = FallbackProvider(
        labeled(FakeProvider(), "A · a"), [("B · b", lambda: labeled(FakeProvider(), "B · b"))]
    )
    with pytest.raises(AIError, match="ne lit les images"):
        asyncio.run(ai.complete_json_images("s", "p", {}, [Image(b"x", "image/png")]))


# --- Rôles choisis dans la liste (AIP-22) ----------------------------------------------------


def _listed(data: dict[str, Any]) -> list[tuple[int, str]]:
    return [(f["connection_id"], f["model"]) for f in data["fallbacks"]]


def _rank(client: TestClient, *entries: tuple[int, str, list[str]]) -> dict[str, Any]:
    body = [{"connection_id": c, "model": m, "roles": r} for c, m, r in entries]
    out = client.put("/api/settings/fallbacks", json={"entries": body})
    assert out.status_code == 200, out.text
    data: dict[str, Any] = out.json()
    return data


def _held(data: dict[str, Any]) -> dict[str, str]:
    base = {c["id"]: c["model"] for c in data["connections"]}
    roles = {**data["roles"], **data["uses"]}
    return {name: r["model"] or base[r["connection_id"]] for name, r in roles.items()}


def test_roles_travel_with_their_line(client: TestClient) -> None:
    conn = add(client, "anthropic", model="opus-5", secret="k1")
    data = _rank(client, (conn, "opus-5", ["main", "coach"]), (conn, "sonnet-5", ["review"]))
    assert _held(data) == {"main": "opus-5", "coach": "opus-5", "review": "sonnet-5"}

    # Changer le modèle d'une ligne met à jour tous ses rôles.
    data = _rank(client, (conn, "opus-6", ["main", "coach"]), (conn, "sonnet-5", ["review"]))
    assert _held(data) == {"main": "opus-6", "coach": "opus-6", "review": "sonnet-5"}
    assert data["active"]["main"].endswith("opus-6")

    # Rôle retiré, ou ligne supprimée : le rôle est libéré.
    data = _rank(client, (conn, "opus-6", ["main"]))
    assert _held(data) == {"main": "opus-6"} and _listed(data) == [(conn, "opus-6")]

    # Sans rôles dans la demande : ils ne changent pas.
    client.put("/api/settings/fallbacks", json={"entries": [{"connection_id": conn}]})
    data = client.get("/api/settings").json()
    assert _held(data) == {"main": "opus-6"}

    twice = [{"connection_id": conn, "model": m, "roles": ["main"]} for m in ("a", "b")]
    assert client.put("/api/settings/fallbacks", json={"entries": twice}).status_code == 422
    unknown = [{"connection_id": conn, "roles": ["chef"]}]
    assert client.put("/api/settings/fallbacks", json={"entries": unknown}).status_code == 422


def test_choices_saved_before_are_shown_in_the_list(client: TestClient) -> None:
    conn = add(client, "anthropic", model="sonnet-5", secret="k1")
    gemini = add(client, "gemini", model="argon", secret="k2")
    roles = {
        "main": {"connection_id": conn, "model": "opus-5"},
        "light": {"connection_id": gemini},
        "review": {"connection_id": conn, "model": "haiku-5"},
    }
    data = client.put("/api/settings/roles", json=roles).json()
    base = [(conn, "sonnet-5"), (gemini, "argon")]
    assert _listed(data) == [(conn, "opus-5"), (conn, "haiku-5"), *base]
    client.put("/api/settings/fallbacks", json={"entries": [{"connection_id": gemini}]})
    data = client.get("/api/settings").json()
    assert _listed(data) == [(conn, "opus-5"), (conn, "haiku-5"), (gemini, "argon")]


def test_new_default_model_of_a_connection_updates_its_line(client: TestClient) -> None:
    conn = add(client, "anthropic", model="opus-5", secret="k1")
    gemini = add(client, "gemini", model="argon", secret="k2")
    _rank(client, (gemini, "argon", []), (conn, "opus-5", ["main", "assistant"]))
    data = client.put(f"/api/settings/connections/{conn}", json={"model": "opus-6"}).json()
    assert _listed(data) == [(gemini, "argon"), (conn, "opus-6")]
    assert _held(data) == {"main": "opus-6", "assistant": "opus-6"}

    # Le nouveau modèle a déjà sa ligne : les rôles restent sur la leur.
    _rank(client, (conn, "opus-6", ["main"]), (conn, "sonnet-5", ["review"]))
    data = client.put(f"/api/settings/connections/{conn}", json={"model": "sonnet-5"}).json()
    assert _listed(data) == [(conn, "opus-6"), (conn, "sonnet-5")]
    assert _held(data) == {"main": "opus-6", "review": "sonnet-5"}

    # Même chose si l'ancien modèle n'avait pas de ligne enregistrée (choix d'avant AIP-22).
    client.put("/api/settings/roles", json={"main": {"connection_id": conn}})
    client.put(
        "/api/settings/fallbacks", json={"entries": [{"connection_id": conn, "model": "haiku-5"}]}
    )
    data = client.put(f"/api/settings/connections/{conn}", json={"model": "haiku-5"}).json()
    assert _held(data)["main"] == "sonnet-5"
    assert _listed(data) == [(conn, "sonnet-5"), (conn, "haiku-5")]


def test_options_are_saved_without_touching_the_roles(client: TestClient) -> None:
    conn = add(client, "anthropic", model="opus-5", secret="k1")
    _rank(client, (conn, "opus-5", ["main", "review"]))
    out = client.put("/api/settings/options", json={"review_iterations": 3, "review_auto": False})
    assert out.status_code == 200, out.text
    data = out.json()
    assert (data["review_iterations"], data["review_auto"]) == (3, False)
    assert _held(data) == {"main": "opus-5", "review": "opus-5"}
    wrong = {"light_min_level": "expert", "light_max_level": "debutant"}
    assert client.put("/api/settings/options", json=wrong).status_code == 422


def test_roles_of_the_list_are_per_account(
    client: TestClient, new_client: Callable[[str], TestClient]
) -> None:
    mine = add(client, "anthropic", model="opus-5", secret="k1")
    _rank(client, (mine, "opus-5", ["main"]))
    other = new_client("autre@example.com")
    stolen = {"entries": [{"connection_id": mine, "model": "opus-5", "roles": ["main"]}]}
    assert other.put("/api/settings/fallbacks", json=stolen).status_code == 422
    other.put("/api/settings/options", json={"review_iterations": 4})
    data = client.get("/api/settings").json()
    assert data["review_iterations"] == 1 and _held(data) == {"main": "opus-5"}
