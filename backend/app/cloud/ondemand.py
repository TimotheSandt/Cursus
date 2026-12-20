"""Fournisseur « session GPU à la demande » (GPU-03, INS-06) : quand une IA a besoin du modèle
d'une connexion « ovh_gpu » arrêtée, elle demande elle-même la session. L'administrateur la
valide (sauf validation automatique sous son montant), puis l'appel continue dès que le
modèle répond. Refusée, expirée ou en échec : l'appel échoue avec la raison."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.ai.base import AIError
from app.auth import crypto
from app.cloud import service
from app.cloud.ovh import CloudError
from app.config import Settings
from app.models import AIConnection, CloudJob, User

WAITING = (service.PROPOSED, "pending", "creating")


class GpuOnDemandProvider:
    name = "ovh_gpu"

    def __init__(
        self,
        factory: Callable[[], Session],
        user_id: int,
        connection_id: int,
        settings: Settings,
        poll_seconds: float = 5.0,
    ) -> None:
        self._factory = factory
        self._user_id = user_id
        self._connection_id = connection_id
        self._settings = settings
        self._poll = poll_seconds

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        from app.ai.http import OpenAICompatibleProvider

        endpoint, key, model = await self.ensure()
        inner = OpenAICompatibleProvider("Session GPU OVH", endpoint, model, key, public_only=True)
        return await inner.complete_json(system, prompt, schema)

    async def _request(self) -> int:
        """Session existante de la connexion, sinon demandée (proposée ou lancée d'office)."""
        with self._factory() as session:
            conn = session.get(AIConnection, self._connection_id)
            user = session.get(User, self._user_id)
            if conn is None or user is None or conn.user_id != user.id:
                raise AIError("Connexion GPU introuvable.")
            current = service._gpu_busy(session, conn.id)
            if current is not None:
                return current.id
            repo, options = conn.model, dict(conn.options or {})
        weights = await service.model_weights(repo)
        with self._factory() as session:
            conn = session.get(AIConnection, self._connection_id)
            user = session.get(User, self._user_id)
            assert conn is not None and user is not None
            prefs = service.preferences(session, user)
            plan = service.gpu_plan(
                repo,
                weights,
                str(options.get("flavor") or "auto"),
                service.allowed_flavors(prefs),
            )
            hours = int(options.get("hours") or 1)
            try:
                job = service.request_gpu(
                    session,
                    user,
                    self._settings,
                    conn,
                    plan,
                    hours=hours,
                    origin="ia",
                    reason=f"Une IA a besoin de {repo} pour une génération en cours.",
                )
            except (CloudError, PermissionError) as exc:
                raise AIError(f"Session GPU impossible : {exc}") from exc
            if job.status == "pending":
                service.spawn_gpu(job.id, self._factory, self._settings)
            return job.id

    async def ensure(self) -> tuple[str, str, str]:
        """Adresse, clé et nom servi de la session une fois prête (attend la validation et
        le démarrage)."""
        job_id = await self._request()
        deadline: datetime | None = None
        while True:
            with self._factory() as session:
                job = session.get(CloudJob, job_id)
                if job is None:
                    raise AIError("Session GPU disparue.")
                if job.status == "running" and job.endpoint and job.secret and job.model:
                    key = crypto.decrypt(self._settings.secret_key, job.secret)
                    return job.endpoint, key, service.served_name(job.model)
                if job.status not in WAITING:
                    why = {
                        "rejected": "refusée",
                        "expired": "non validée à temps",
                        "stopping": "arrêtée",
                    }.get(job.status, job.error or "arrêtée")
                    raise AIError(f"Session GPU {why} : génération interrompue.")
                if deadline is None:
                    # Depuis la création de la demande (elle peut être plus ancienne que l'appel).
                    created = job.created_at
                    if created.tzinfo is None:
                        created = created.replace(tzinfo=UTC)
                    deadline = created + timedelta(
                        minutes=service.PROPOSAL_MINUTES + job.start_minutes
                    )
            if datetime.now(UTC) > deadline:
                raise AIError("Session GPU pas prête à temps : génération interrompue.")
            await asyncio.sleep(self._poll)
