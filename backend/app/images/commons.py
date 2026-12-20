"""Recherche d'images libres sur Wikimedia Commons (licences libres, auteur et licence connus).

Adresses fixes : l'API de Commons et ses miniatures sur upload.wikimedia.org. Rien de ce
qu'un utilisateur ou une IA écrit ne sert d'adresse : la requête n'est qu'un mot-clé.
"""

import asyncio
import html
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx2

from app.ai.base import Image

API_URL = "https://commons.wikimedia.org/w/api.php"
UPLOAD_PREFIX = "https://upload.wikimedia.org/"
PAGE_PREFIX = "https://commons.wikimedia.org/"
# Largeur des miniatures affichées et montrées à l'IA.
THUMB_WIDTH = 1024
MAX_IMAGE_BYTES = 5_000_000
_TIMEOUT = httpx2.Timeout(20.0, connect=10.0)
_USER_AGENT = "Cursus/1.0 (application d'apprentissage open source)"


def user_agent() -> str:
    """Politique de Wikimedia : un User-Agent qui décrit l'outil et, si l'administrateur l'a
    donné (COMMONS_CONTACT), un contact."""
    from app.config import get_settings

    contact = (get_settings().commons_contact or "").strip()
    return f"Cursus/1.0 ({contact})" if contact else _USER_AGENT


_MEDIA_TYPES = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "gif": "image/gif",
}
_TAGS = re.compile(r"<[^>]+>")


# Wikimedia limite les rafales (429) : une seule nouvelle tentative, après au plus 5 s.
MAX_RETRY_WAIT = 5.0


def _wait_of(response: httpx2.Response) -> float:
    try:
        return min(MAX_RETRY_WAIT, max(0.0, float(response.headers.get("retry-after", "2"))))
    except ValueError:
        return 2.0


class CommonsError(Exception):
    """Commons injoignable ou réponse inattendue."""


@dataclass(frozen=True)
class Candidate:
    title: str
    url: str  # miniature (THUMB_WIDTH px de large au plus)
    page_url: str
    width: int
    height: int
    author: str
    license: str
    license_url: str | None
    description: str


def _text(value: Any, limit: int = 300) -> str:
    """Texte brut d'une métadonnée HTML de Commons."""
    if not isinstance(value, str):
        return ""
    cleaned = " ".join(html.unescape(_TAGS.sub(" ", value)).split())
    return cleaned[:limit]


# Commons donne ses miniatures sur thumb.wikimedia.org (avec des paramètres de suivi) ;
# le même chemin est servi par upload.wikimedia.org (vérifié le 2026-12-20).
_IMAGE_HOSTS = {"upload.wikimedia.org", "thumb.wikimedia.org"}


def normalize(url: Any) -> str | None:
    """Adresse d'image de Commons ramenée à upload.wikimedia.org, sans paramètres ; None si
    elle vient d'ailleurs."""
    if not isinstance(url, str):
        return None
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in _IMAGE_HOSTS or not parts.path:
        return None
    return f"{UPLOAD_PREFIX.rstrip('/')}{parts.path}"


def media_type(url: str) -> str | None:
    ext = url.rsplit("?", 1)[0].rsplit(".", 1)[-1].lower()
    return _MEDIA_TYPES.get(ext)


def _candidate(page: Any) -> Candidate | None:
    if not isinstance(page, dict):
        return None
    infos = page.get("imageinfo")
    if not isinstance(infos, list) or not infos or not isinstance(infos[0], dict):
        return None
    info = infos[0]
    url = normalize(info.get("thumburl") or info.get("url"))
    page_url = info.get("descriptionurl")
    if url is None or media_type(url) is None:
        return None
    if not isinstance(page_url, str) or not page_url.startswith(PAGE_PREFIX):
        return None
    raw_meta = info.get("extmetadata")
    meta: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}

    def field(name: str) -> str:
        entry = meta.get(name)
        return _text(entry.get("value")) if isinstance(entry, dict) else ""

    license_url = field("LicenseUrl")
    width = info.get("thumbwidth") or info.get("width") or 0
    height = info.get("thumbheight") or info.get("height") or 0
    return Candidate(
        title=_text(page.get("title"), 200).removeprefix("File:"),
        url=url,
        page_url=page_url,
        width=width if isinstance(width, int) else 0,
        height=height if isinstance(height, int) else 0,
        author=field("Artist") or "Auteur inconnu",
        license=field("LicenseShortName") or "Licence libre",
        license_url=license_url if license_url.startswith("https://") else None,
        description=field("ImageDescription"),
    )


class Commons:
    # Remplaçable dans les tests (httpx2.MockTransport).
    transport: httpx2.AsyncBaseTransport | None = None

    @classmethod
    def _client(cls) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(
            timeout=_TIMEOUT,
            headers={"User-Agent": user_agent()},
            follow_redirects=False,
            transport=cls.transport,
        )

    @classmethod
    async def search(cls, query: str, limit: int = 6) -> list[Candidate]:
        """Images (photos, cartes, gravures…) qui correspondent aux mots-clés, les meilleures
        d'abord."""
        params: dict[str, str | int] = {
            "action": "query",
            "format": "json",
            "formatversion": 2,
            "generator": "search",
            "gsrsearch": f"{query[:200]} filetype:bitmap",
            "gsrnamespace": 6,
            "gsrlimit": limit,
            "prop": "imageinfo",
            "iiprop": "url|size|extmetadata",
            "iiurlwidth": THUMB_WIDTH,
            "iiextmetadatafilter": "Artist|LicenseShortName|LicenseUrl|ImageDescription",
        }
        try:
            async with cls._client() as client:
                response = await client.get(API_URL, params=params)
                if response.status_code == 429:
                    await asyncio.sleep(_wait_of(response))
                    response = await client.get(API_URL, params=params)
        except httpx2.HTTPError as exc:
            raise CommonsError(f"Commons injoignable ({type(exc).__name__})") from exc
        if response.status_code != 200:
            raise CommonsError(f"Commons : erreur {response.status_code}")
        try:
            body = response.json()
        except ValueError as exc:
            raise CommonsError("Commons : réponse illisible") from exc
        pages = body.get("query", {}).get("pages", []) if isinstance(body, dict) else []
        if not isinstance(pages, list):
            return []
        pages = sorted(
            (p for p in pages if isinstance(p, dict)),
            key=lambda p: p.get("index", 0) if isinstance(p.get("index"), int) else 0,
        )
        return [c for c in (_candidate(p) for p in pages) if c is not None]

    @classmethod
    async def download(cls, url: str) -> Image:
        """Miniature d'une image de Commons (upload.wikimedia.org seulement)."""
        kind = media_type(url)
        if not url.startswith(UPLOAD_PREFIX) or kind is None:
            raise CommonsError("Adresse d'image refusée")
        try:
            async with cls._client() as client:
                for attempt in range(2):
                    async with client.stream("GET", url) as response:
                        if response.status_code == 429 and attempt == 0:
                            await asyncio.sleep(_wait_of(response))
                            continue
                        if response.status_code != 200:
                            raise CommonsError(f"Image : erreur {response.status_code}")
                        data = bytearray()
                        async for piece in response.aiter_bytes():
                            data += piece
                            if len(data) > MAX_IMAGE_BYTES:
                                raise CommonsError("Image trop lourde")
                        return Image(bytes(data), kind)
        except httpx2.HTTPError as exc:
            raise CommonsError(f"Image injoignable ({type(exc).__name__})") from exc
        raise CommonsError("Image : trop de requêtes (429)")
