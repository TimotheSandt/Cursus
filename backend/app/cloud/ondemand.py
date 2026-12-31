"""Fournisseur « session GPU » (GPU-03) quand la session de la connexion « ovh_gpu » n'est
pas prête. La session se lance seulement par l'utilisateur (Réglages > IA) : une IA ne la
demande jamais elle-même (Timothe, 2026-12-20). Si elle démarre (lancée à l'instant), l'appel
attend qu'elle réponde ; sinon il échoue avec un message clair."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.ai.base import AIError
from app.auth import crypto
from app.cloud import service
from app.config import Settings
from app.models import CloudJob

STARTING = ("pending", "creating")
STOPPED = "Session GPU arrêtée : démarre-la dans Réglages > IA avant de l'utiliser."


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

    async def ensure(self) -> tuple[str, str, str]:
        """Adresse, clé et nom servi de la session une fois prête ; AIError si elle est
        arrêtée ou ne démarre pas à temps."""
        with self._factory() as session:
            job = service._gpu_busy(session, self._connection_id)
            if (
                job is None
                or job.user_id != self._user_id
                or job.status
                not in (
                    *STARTING,
                    "running",
                )
            ):
                raise AIError(STOPPED)
            job_id = job.id
            created = (
                job.created_at if job.created_at.tzinfo else job.created_at.replace(tzinfo=UTC)
            )
            # Marge en plus du délai de run_gpu (qui part du passage en « creating »).
            deadline = created + timedelta(minutes=job.start_minutes + service.GPU_START_MARGIN)
        while True:
            with self._factory() as session:
                current = session.get(CloudJob, job_id)
                if current is None:
                    raise AIError(STOPPED)
                if (
                    current.status == "running"
                    and current.endpoint
                    and current.secret
                    and current.model
                ):
                    key = crypto.decrypt(self._settings.secret_key, current.secret)
                    return current.endpoint, key, service.served_name(current.model)
                if current.status not in STARTING:
                    raise AIError(
                        f"Session GPU {current.error or 'arrêtée'} : génération interrompue."
                    )
            if datetime.now(UTC) > deadline:
                raise AIError("Session GPU pas prête à temps : génération interrompue.")
            await asyncio.sleep(self._poll)
