"""Client de l'API OVHcloud (signature « $1$ ») et instances Public Cloud.

Chemins vérifiés le 2026-12-20 dans le fournisseur Terraform officiel d'OVH : création
asynchrone (`POST /cloud/project/{p}/region/{r}/instance` puis opération à suivre), lecture,
liste et suppression d'instance.
"""

import asyncio
import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

import httpx2


class CloudError(Exception):
    """Échec côté fournisseur de cloud (message en français, montrable)."""


def signature(secret: str, consumer: str, method: str, url: str, body: str, ts: str) -> str:
    raw = "+".join([secret, consumer, method.upper(), url, body, ts])
    return "$1$" + hashlib.sha1(raw.encode()).hexdigest()


@dataclass(frozen=True)
class Instance:
    id: str
    name: str
    status: str  # BUILD, ACTIVE, SHUTOFF, ERROR, DELETED…
    created: datetime | None
    ip: str | None = None  # IPv4 publique


class Cloud(Protocol):
    async def create(self, name: str, user_data: str, *, gpu_flavor: str | None = None) -> str: ...
    async def get(self, instance_id: str) -> Instance | None: ...
    async def list(self) -> list[Instance]: ...
    async def delete(self, instance_id: str) -> None: ...


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _public_ipv4(item: dict[str, Any]) -> str | None:
    for addr in item.get("ipAddresses") or []:
        if isinstance(addr, dict) and addr.get("type") == "public" and addr.get("version") == 4:
            return str(addr.get("ip"))
    return None


def _instance(item: dict[str, Any]) -> Instance:
    return Instance(
        id=str(item.get("id", "")),
        name=str(item.get("name", "")),
        status=str(item.get("status", "")).upper(),
        created=_parse_time(item.get("created")),
        ip=_public_ipv4(item),
    )


@dataclass
class OvhCloud:
    endpoint: str
    application_key: str
    application_secret: str
    consumer_key: str
    project_id: str
    region: str
    flavor_id: str
    image_id: str
    transport: httpx2.AsyncBaseTransport | None = None
    poll_seconds: float = 3.0
    _delta: int | None = field(default=None, init=False)

    async def _request(self, method: str, path: str, payload: Any = None) -> Any:
        url = self.endpoint.rstrip("/") + path
        body = "" if payload is None else json.dumps(payload, separators=(",", ":"))
        async with httpx2.AsyncClient(transport=self.transport, timeout=60.0) as client:
            if self._delta is None:
                now = await client.get(self.endpoint.rstrip("/") + "/auth/time")
                now.raise_for_status()
                self._delta = int(now.json()) - int(time.time())
            ts = str(int(time.time()) + self._delta)
            headers = {
                "X-Ovh-Application": self.application_key,
                "X-Ovh-Consumer": self.consumer_key,
                "X-Ovh-Timestamp": ts,
                "X-Ovh-Signature": signature(
                    self.application_secret, self.consumer_key, method, url, body, ts
                ),
            }
            if payload is not None:
                headers["Content-Type"] = "application/json"
            try:
                response = await client.request(method, url, content=body or None, headers=headers)
            except httpx2.HTTPError as exc:
                raise CloudError(f"OVH injoignable : {exc}") from exc
        if response.status_code == 404:
            return None
        if response.status_code >= 400:
            try:
                detail = response.json().get("message", response.text)
            except ValueError:
                detail = response.text
            raise CloudError(f"OVH a refusé ({response.status_code}) : {detail[:300]}")
        return response.json() if response.content else None

    gpu_image_id: str = ""

    async def flavor_by_name(self, name: str) -> str:
        """Identifiant OVH d'un modèle d'instance (« h100-380 ») dans la région."""
        items = await self._request(
            "GET", f"/cloud/project/{self.project_id}/flavor?region={self.region}"
        )
        for item in items or []:
            if isinstance(item, dict) and item.get("name") == name and item.get("id"):
                return str(item["id"])
        raise CloudError(f"Modèle d'instance « {name} » indisponible dans {self.region}.")

    async def create(self, name: str, user_data: str, *, gpu_flavor: str | None = None) -> str:
        """Crée l'instance ; avec `gpu_flavor` (nom OVH), une instance GPU sur l'image GPU."""
        p, r = self.project_id, self.region
        flavor = await self.flavor_by_name(gpu_flavor) if gpu_flavor else self.flavor_id
        image = self.gpu_image_id if gpu_flavor else self.image_id
        op = await self._request(
            "POST",
            f"/cloud/project/{p}/region/{r}/instance",
            {
                "name": name,
                "billingPeriod": "hourly",
                "bulk": 1,
                "flavor": {"id": flavor},
                "bootFrom": {"imageId": image},
                "network": {"public": True},
                "userData": user_data,
            },
        )
        if not isinstance(op, dict) or "id" not in op:
            raise CloudError("OVH n'a pas renvoyé d'opération de création.")
        for _ in range(120):
            state = await self._request("GET", f"/cloud/project/{p}/operation/{op['id']}")
            status = (state or {}).get("status")
            if status == "in-error":
                raise CloudError("OVH n'a pas pu créer l'instance.")
            if status == "completed":
                found = state.get("resourceId")
                for sub in state.get("subOperations") or []:
                    if not found and sub.get("action") == "instance#create":
                        found = sub.get("resourceId")
                if found:
                    return str(found)
                raise CloudError("Instance créée sans identifiant renvoyé.")
            await asyncio.sleep(self.poll_seconds)
        raise CloudError("La création de l'instance n'a pas abouti à temps.")

    async def get(self, instance_id: str) -> Instance | None:
        item = await self._request(
            "GET", f"/cloud/project/{self.project_id}/instance/{instance_id}"
        )
        return _instance(item) if isinstance(item, dict) else None

    async def list(self) -> list[Instance]:
        items = await self._request("GET", f"/cloud/project/{self.project_id}/instance")
        return [_instance(i) for i in items or [] if isinstance(i, dict)]

    async def delete(self, instance_id: str) -> None:
        await self._request("DELETE", f"/cloud/project/{self.project_id}/instance/{instance_id}")
