"""Faux Google, GitHub et Discord : codes et jetons vérifiés comme chez les vrais."""

import base64
import hashlib
import json
from typing import Any
from urllib.parse import parse_qs, parse_qsl, urlsplit

import httpx2

CLIENT_ID = "client-de-test"
SECRET = "secret-de-test"

TOKEN_URLS = {
    "https://oauth2.googleapis.com/token",
    "https://github.com/login/oauth/access_token",
    "https://discord.com/api/oauth2/token",
}


class FakeServices:
    """`person` : celle qui accepte chez le service."""

    def __init__(self) -> None:
        self.person: dict[str, Any] = {"id": "42", "email": "lea@example.com", "verified": True}
        self.codes: dict[str, dict[str, str]] = {}
        self.down = False

    def accept(self, url: str) -> tuple[str, str]:
        """Ce que fait la personne chez le service : renvoie (code, state)."""
        query = dict(parse_qsl(urlsplit(url).query))
        assert query["client_id"] == CLIENT_ID and query["code_challenge_method"] == "S256"
        code = f"code-{len(self.codes)}"
        self.codes[code] = query
        return code, query["state"]

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self._answer)

    def _answer(self, request: httpx2.Request) -> httpx2.Response:
        if self.down:
            raise httpx2.ConnectError("injoignable")
        url = str(request.url)
        if url in TOKEN_URLS:
            return self._token({k: v[0] for k, v in parse_qs(request.content.decode()).items()})
        if request.headers.get("authorization") != "Bearer jeton":
            return httpx2.Response(401, json={})
        p = self.person
        body: Any
        if url == "https://openidconnect.googleapis.com/v1/userinfo":
            body = {"sub": p["id"], "email": p["email"], "email_verified": p["verified"]}
        elif url == "https://api.github.com/user":
            body = {"id": int(p["id"]), "email": "affiche@example.com"}
        elif url == "https://api.github.com/user/emails":
            body = [
                {"email": "vieux@example.com", "primary": False, "verified": True},
                {"email": p["email"], "primary": True, "verified": p["verified"]},
            ]
        elif url == "https://discord.com/api/v10/users/@me":
            body = {"id": p["id"], "email": p["email"], "verified": p["verified"]}
        else:
            raise AssertionError(url)
        return httpx2.Response(200, content=json.dumps(body))

    def _token(self, form: dict[str, str]) -> httpx2.Response:
        if (form["client_id"], form["client_secret"]) != (CLIENT_ID, SECRET):
            return httpx2.Response(401, json={"error": "invalid_client"})
        asked = self.codes.pop(form["code"], None)
        digest = hashlib.sha256(form["code_verifier"].encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        if (
            asked is None
            or asked["code_challenge"] != challenge
            or asked["redirect_uri"] != form["redirect_uri"]
        ):
            return httpx2.Response(400, json={"error": "invalid_grant"})
        return httpx2.Response(200, json={"access_token": "jeton"})
