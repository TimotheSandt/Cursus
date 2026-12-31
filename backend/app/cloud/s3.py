"""Liens présignés (AWS Signature V4) pour l'Object Storage S3 d'OVH, et petit client.

Aucune bibliothèque S3 : un lien présigné suffit pour lire, écrire ou supprimer un objet, et
c'est lui seul (jamais une clé) que reçoit l'instance jetable.
"""

import hashlib
import hmac
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from urllib.parse import quote, urlsplit

import httpx2


def _sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()


def presign(
    method: str,
    url: str,
    *,
    access_key: str,
    secret_key: str,
    region: str,
    expires: int,
    now: datetime | None = None,
) -> str:
    """Lien présigné valable `expires` secondes (charge non signée, seul l'en-tête Host)."""
    now = now or datetime.now(UTC)
    parts = urlsplit(url)
    host = parts.netloc
    path = quote(parts.path or "/", safe="/-_.~")
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    day = now.strftime("%Y%m%d")
    scope = f"{day}/{region}/s3/aws4_request"
    params = {
        "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
        "X-Amz-Credential": f"{access_key}/{scope}",
        "X-Amz-Date": amz_date,
        "X-Amz-Expires": str(expires),
        "X-Amz-SignedHeaders": "host",
    }
    query = "&".join(
        f"{quote(k, safe='-_.~')}={quote(v, safe='-_.~')}" for k, v in sorted(params.items())
    )
    canonical = "\n".join(
        [method.upper(), path, query, f"host:{host}", "", "host", "UNSIGNED-PAYLOAD"]
    )
    to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            scope,
            hashlib.sha256(canonical.encode()).hexdigest(),
        ]
    )
    key = _sign(("AWS4" + secret_key).encode(), day)
    for part in (region, "s3", "aws4_request"):
        key = _sign(key, part)
    signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    return f"{parts.scheme}://{host}{path}?{query}&X-Amz-Signature={signature}"


class ObjectStore(Protocol):
    def link(self, method: str, key: str, expires: int) -> str: ...
    async def put(self, key: str, data: bytes) -> None: ...
    async def get(self, key: str) -> bytes | None: ...
    async def delete(self, key: str) -> None: ...


@dataclass
class S3Store:
    """Conteneur S3 (style chemin : https://s3.<région>.io.cloud.ovh.net/<conteneur>/<clé>)."""

    endpoint: str
    bucket: str
    access_key: str
    secret_key: str
    region: str
    transport: httpx2.AsyncBaseTransport | None = None

    def link(self, method: str, key: str, expires: int) -> str:
        url = f"{self.endpoint.rstrip('/')}/{self.bucket}/{key}"
        return presign(
            method,
            url,
            access_key=self.access_key,
            secret_key=self.secret_key,
            region=self.region,
            expires=expires,
        )

    async def _call(self, method: str, key: str, data: bytes | None = None) -> httpx2.Response:
        async with httpx2.AsyncClient(transport=self.transport, timeout=60.0) as client:
            return await client.request(method, self.link(method, key, 300), content=data)

    async def put(self, key: str, data: bytes) -> None:
        response = await self._call("PUT", key, data)
        response.raise_for_status()

    async def get(self, key: str) -> bytes | None:
        response = await self._call("GET", key)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.content

    async def delete(self, key: str) -> None:
        response = await self._call("DELETE", key)
        if response.status_code not in (200, 204, 404):
            response.raise_for_status()


@dataclass
class MemoryStore:
    """Stockage en mémoire (tests, staging sans OVH)."""

    objects: dict[str, bytes]

    def link(self, method: str, key: str, expires: int) -> str:
        return f"memory://{method.lower()}/{key}"

    async def put(self, key: str, data: bytes) -> None:
        self.objects[key] = data

    async def get(self, key: str) -> bytes | None:
        return self.objects.get(key)

    async def delete(self, key: str) -> None:
        self.objects.pop(key, None)
