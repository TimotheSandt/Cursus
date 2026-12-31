"""Faux fournisseur de cloud : rien n'est créé chez OVH (tests, staging, CLOUD_PROVIDER=fake).

Chaque lecture fait avancer l'instance : BUILD → ACTIVE → résultat simulé écrit → SHUTOFF.
"""

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.cloud.ovh import Instance
from app.cloud.s3 import ObjectStore

SIMULATED = "(simulation : aucun script n'a été lancé, le fournisseur de cloud est « fake »)"


def result_key(job_id: int) -> str:
    return f"jobs/{job_id}/result.json"


@dataclass
class FakeCloud:
    store: ObjectStore
    instances: dict[str, Instance] = field(default_factory=dict)
    deleted: list[str] = field(default_factory=list)
    # Pour les tests : l'instance ne finit jamais (ramasse-miettes).
    hang: bool = False
    _count: int = 0

    flavors: list[str | None] = field(default_factory=list)

    async def create(self, name: str, user_data: str, *, gpu_flavor: str | None = None) -> str:
        self.flavors.append(gpu_flavor)
        self._count += 1
        instance_id = f"fake-{self._count}"
        self.instances[instance_id] = Instance(
            instance_id, name, "BUILD", datetime.now(UTC), f"203.0.113.{self._count}"
        )
        return instance_id

    async def get(self, instance_id: str) -> Instance | None:
        inst = self.instances.get(instance_id)
        if inst is None:
            return None
        if inst.status == "BUILD":
            inst = Instance(inst.id, inst.name, "ACTIVE", inst.created, inst.ip)
        elif inst.status == "ACTIVE" and not self.hang and inst.name.startswith("cursus-job-"):
            job_id = int(inst.name.rsplit("-", 1)[-1])
            result = {"exit_code": 0, "stdout": SIMULATED, "stderr": "", "files": {}}
            await self.store.put(result_key(job_id), json.dumps(result).encode())
            inst = Instance(inst.id, inst.name, "SHUTOFF", inst.created, inst.ip)
        self.instances[instance_id] = inst
        return inst

    async def list(self) -> list[Instance]:
        return list(self.instances.values())

    async def delete(self, instance_id: str) -> None:
        if self.instances.pop(instance_id, None) is not None:
            self.deleted.append(instance_id)
