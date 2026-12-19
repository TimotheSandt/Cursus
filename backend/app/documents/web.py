"""Lecture d'une page web (adresse donnée par l'élève) pour en faire un document.

L'adresse est saisie par un utilisateur : elle pourrait viser le réseau interne du serveur.
Comme pour les fournisseurs d'IA (`app.ai.http`), on n'accepte que https, chaque nom doit
résoudre vers des IP publiques et la connexion se fait à l'IP vérifiée. Les redirections sont
suivies à la main (5 au plus), chacune revérifiée, et la taille lue est plafonnée.
"""

import asyncio
import re
import zlib
from collections import Counter
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx2

from app.ai.base import AIError
from app.ai.http import resolve_public as resolve_public  # remplaçable (tests, e2e)
from app.documents.extract import ExtractionError, Page, extract_pages

MAX_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 5
TOTAL_SECONDS = 20.0  # pour toute la lecture, redirections comprises
_TIMEOUT = httpx2.Timeout(15.0, connect=10.0)
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; Cursus/0.1; lecture de page pour un cours)",
    "Accept": "text/html,application/xhtml+xml,text/plain,text/markdown,application/pdf;q=0.9",
    "Accept-Language": "fr,en;q=0.8",
    # Seulement des compressions que l'on sait décompresser en bornant la taille produite.
    "Accept-Encoding": "gzip, deflate",
}


class WebError(ExtractionError):
    """Page inaccessible, refusée ou sans texte exploitable."""


@dataclass(frozen=True)
class WebPage:
    url: str  # adresse finale, après les redirections
    title: str
    kind: str  # « web » (HTML ou texte) ou « pdf »
    size: int
    pages: list[Page]


def check_page_url(url: str) -> str:
    """Adresse nettoyée (sans ancre) ; WebError si elle est inutilisable."""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise WebError("Adresse invalide : elle doit commencer par https://")
    if parts.username or parts.password:
        raise WebError("L'adresse ne doit pas contenir d'identifiants")
    return urlunsplit((parts.scheme, parts.netloc, parts.path or "/", parts.query, ""))


class Fetcher:
    # Remplaçable dans les tests (httpx2.MockTransport).
    transport: httpx2.AsyncBaseTransport | None = None

    @classmethod
    async def get(cls, url: str) -> tuple[str, httpx2.Response, bytes]:
        """Adresse finale, réponse et corps (MAX_BYTES au plus), en TOTAL_SECONDS au plus."""
        try:
            async with asyncio.timeout(TOTAL_SECONDS):
                return await cls._get(url)
        except TimeoutError as exc:
            raise WebError(f"Page trop lente (plus de {TOTAL_SECONDS:g} s)") from exc

    @classmethod
    async def _get(cls, url: str) -> tuple[str, httpx2.Response, bytes]:
        for _ in range(MAX_REDIRECTS + 1):
            url = check_page_url(url)
            try:
                ip = await resolve_public(url)
            except AIError as exc:
                raise WebError(str(exc)) from exc
            target = httpx2.URL(url)
            # Connexion à l'IP vérifiée ; Host et SNI (certificat) gardent le nom d'origine.
            headers = {**_HEADERS, "Host": target.netloc.decode("ascii")}
            extensions: dict[str, Any] = {"sni_hostname": target.host}
            try:
                async with httpx2.AsyncClient(
                    timeout=_TIMEOUT, follow_redirects=False, transport=cls.transport
                ) as client:
                    request = client.build_request(
                        "GET", target.copy_with(host=ip), headers=headers, extensions=extensions
                    )
                    response = await client.send(request, stream=True)
                    try:
                        if response.is_redirect:
                            location = response.headers.get("location", "")
                            if not location:
                                raise WebError("La page redirige sans indiquer où")
                            url = urljoin(url, location)
                            continue
                        if response.status_code != 200:
                            raise WebError(f"La page répond par une erreur {response.status_code}")
                        raw = bytearray()
                        async for piece in response.aiter_raw():
                            raw += piece
                            if len(raw) > MAX_BYTES:
                                raise WebError("Page trop volumineuse (5 Mo au plus)")
                        encoding = response.headers.get("content-encoding", "").strip().lower()
                        return url, response, _decompress(bytes(raw), encoding)
                    finally:
                        await response.aclose()
            except httpx2.HTTPError as exc:
                raise WebError(f"Page inaccessible ({type(exc).__name__})") from exc
        raise WebError("Trop de redirections")


def _decompress(raw: bytes, encoding: str) -> bytes:
    """Corps décompressé, MAX_BYTES au plus (une petite archive peut cacher un énorme texte)."""
    if encoding in ("", "identity"):
        return raw
    if encoding not in ("gzip", "x-gzip", "deflate"):
        raise WebError(f"Compression non prise en charge : {encoding}")
    # 47 : en-tête gzip ou zlib détecté ; deflate « brut » (sans en-tête) : -15.
    for wbits in (47, -15):
        inflater = zlib.decompressobj(wbits)
        try:
            body = inflater.decompress(raw, MAX_BYTES + 1)
        except zlib.error:
            continue
        if len(body) > MAX_BYTES or inflater.unconsumed_tail:
            raise WebError("Page trop volumineuse (5 Mo au plus)")
        return body
    raise WebError("Page compressée illisible")


async def fetch_page(url: str) -> WebPage:
    final_url, response, body = await Fetcher.get(url)
    content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
    charset = response.charset_encoding
    # Lecture du HTML ou du PDF hors de la boucle d'événements (plusieurs secondes possibles).
    return await asyncio.to_thread(_parse, final_url, content_type, charset, body)


def _parse(final_url: str, content_type: str, charset: str | None, body: bytes) -> WebPage:
    host = urlsplit(final_url).hostname or final_url
    if content_type == "application/pdf" or (
        not content_type and urlsplit(final_url).path.lower().endswith(".pdf")
    ):
        name = urlsplit(final_url).path.rsplit("/", 1)[-1] or host
        return WebPage(final_url, name, "pdf", len(body), extract_pages("page.pdf", body))
    try:
        text = body.decode(charset or _meta_charset(body) or "utf-8", "replace")
    except LookupError:  # jeu de caractères inconnu annoncé par la page
        text = body.decode("utf-8", "replace")
    if content_type in ("text/html", "application/xhtml+xml", ""):
        title, content = html_to_text(text)
    elif content_type in ("text/plain", "text/markdown", "text/x-markdown"):
        title, content = "", text
    else:
        raise WebError(f"Type de contenu non pris en charge : {content_type}")
    if len(content.strip()) < 200:
        raise WebError(
            "Presque aucun texte sur cette page (contenu affiché en JavaScript, ou accès "
            "réservé ?). Essaie une autre adresse ou importe le contenu en fichier."
        )
    pages = extract_pages("page.txt", content.encode())  # nettoyage commun aux documents
    return WebPage(final_url, (title or host)[:300], "web", len(body), pages)


def _meta_charset(body: bytes) -> str | None:
    match = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", body[:4096], re.IGNORECASE)
    return match.group(1).decode("ascii") if match else None


# Balises dont le contenu n'est pas du texte à lire (menus, scripts, formulaires…).
_SKIP = {
    "script", "style", "noscript", "svg", "template", "iframe", "nav", "header", "footer",
    "aside", "form", "button", "select", "textarea", "head",
}  # fmt: skip
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source",
         "track", "wbr"}  # fmt: skip
_BLOCKS = {
    "p", "div", "section", "article", "main", "ul", "ol", "table", "tr", "pre", "blockquote",
    "dl", "dt", "dd", "figure", "figcaption", "details", "summary", "hr",
}  # fmt: skip
_HEADINGS = {"h1": "# ", "h2": "## ", "h3": "### ", "h4": "#### ", "h5": "##### ", "h6": "###### "}


# Balises dont la fin peut être omise : une nouvelle balise ferme la précédente.
_IMPLIED = {"li": {"li"}, "dt": {"dt", "dd"}, "dd": {"dt", "dd"}, "tr": {"tr", "td", "th"},
            "td": {"td", "th"}, "th": {"td", "th"}, "option": {"option"}}  # fmt: skip
# Seules balises permises dans <head> : toute autre (<body>, <p>…) le ferme (</head> facultatif).
_HEAD_TAGS = {"title", "meta", "link", "style", "script", "base", "noscript", "template"}


class _TextParser(HTMLParser):
    """Texte lisible d'une page. Une pile des balises ouvertes suit la structure, fins omises
    comprises (</li>, </p>… sont facultatives en HTML) : une zone ignorée (menu, élément
    `hidden`…) se termine quand la balise qui l'a ouverte est fermée, explicitement ou non."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []  # toute la page
        self.main: list[str] = []  # contenu de <main> / <article>
        self.title = ""
        self._stack: list[str] = []
        self._open: Counter[str] = Counter()  # balises de la pile, pour des tests en O(1)
        self._skip_at: int | None = None  # profondeur de la balise qui a ouvert la zone ignorée
        self._in_title = False

    def _emit(self, text: str) -> None:
        self.parts.append(text)
        if self._open["main"] or self._open["article"]:
            self.main.append(text)

    def _pop(self) -> str:
        tag = self._stack.pop()
        self._open[tag] -= 1
        if self._skip_at is not None and len(self._stack) <= self._skip_at:
            self._skip_at = None
        return tag

    def _close_implied(self, tag: str) -> None:
        if self._open["head"] and not self._open["template"] and tag not in _HEAD_TAGS:
            while self._pop() != "head":
                pass
        closes = _IMPLIED.get(tag, set())
        if tag in _BLOCKS or tag in _HEADINGS or tag == "li":
            closes = closes | {"p"}  # un bloc ferme le paragraphe en cours
        while self._stack and self._stack[-1] in closes:
            self._pop()
            closes = closes - {"p"}  # au plus un paragraphe, puis la balise sœur

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "title":
            self._in_title = True
        if tag in _VOID:
            if tag == "br" and self._skip_at is None:
                self._emit("\n")
            return
        self._close_implied(tag)
        if self._skip_at is None and (tag in _SKIP or ("hidden", None) in attrs):
            self._skip_at = len(self._stack)
        self._stack.append(tag)
        self._open[tag] += 1
        if self._skip_at is not None:
            return
        if tag in _HEADINGS:
            self._emit("\n\n" + _HEADINGS[tag])
        elif tag == "li":
            self._emit("\n- ")
        elif tag in ("td", "th"):
            self._emit(" | ")
        elif tag in _BLOCKS:
            self._emit("\n\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        if tag in _VOID or not self._open[tag]:
            return  # balise fermante orpheline : sans effet
        skipped = self._skip_at is not None
        while self._pop() != tag:
            pass
        if not skipped and (tag in _HEADINGS or tag in _BLOCKS):
            self._emit("\n\n")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
            return
        if self._skip_at is not None:
            return
        self._emit(data if self._open["pre"] else re.sub(r"\s+", " ", data))


def html_to_text(html: str) -> tuple[str, str]:
    """Titre et texte lisible d'une page HTML ; le contenu principal (<main>, <article>) est
    préféré au reste quand il est assez long."""
    parser = _TextParser()
    parser.feed(html)
    parser.close()
    main = "".join(parser.main)
    text = main if len(main.strip()) >= 500 else "".join(parser.parts)
    lines = [line.strip() for line in text.split("\n")]
    text = "\n".join(line for line in lines if line not in ("-", "|"))
    return re.sub(r"\s+", " ", parser.title).strip(), text
