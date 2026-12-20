"""Lancer un script de l'IA sur une instance OVH jetable, en suivre le coût, ramasser les restes.

Réservé à l'administrateur tant qu'il n'y a pas de paiement (Q15 à Q18). Le script ne tourne
jamais sur le VPS : il part dans le stockage S3, l'instance le lit par un lien présigné, le
lance sans réseau et renvoie son résultat par un autre lien. Cursus supprime l'instance dès la
fin, et le ramasse-miettes supprime toute instance « cursus-job-* » restée trop longtemps.
"""

import asyncio
import io
import json
import logging
import tarfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import PurePosixPath

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cloud.bootstrap import PACKAGES, user_data
from app.cloud.fake import FakeCloud, result_key
from app.cloud.ovh import Cloud, CloudError, OvhCloud
from app.cloud.s3 import MemoryStore, ObjectStore, S3Store
from app.config import Settings
from app.models import CloudJob, User

logger = logging.getLogger("cursus.cloud")

PREFIX = "cursus-job-"
# Démarrage et extinction comptés dans l'estimation (minutes).
BOOT_MINUTES = 3
# Marge du ramasse-miettes au-delà de la durée prévue (minutes).
GRACE_MINUTES = 15
ACTIVE = ("pending", "creating", "running")


@dataclass
class Backend:
    cloud: Cloud
    store: ObjectStore


_fake: Backend | None = None


def backend(settings: Settings) -> Backend | None:
    """Fournisseur configuré, ou None (désactivé ou incomplet)."""
    global _fake
    if settings.cloud_provider == "fake":
        if _fake is None:
            memory = MemoryStore({})
            _fake = Backend(FakeCloud(memory), memory)
        return _fake
    if settings.cloud_provider != "ovh":
        return None
    needed = (
        settings.ovh_application_key,
        settings.ovh_application_secret,
        settings.ovh_consumer_key,
        settings.ovh_project_id,
        settings.ovh_flavor_id,
        settings.ovh_image_id,
        settings.s3_endpoint,
        settings.s3_bucket,
        settings.s3_access_key,
        settings.s3_secret_key,
    )
    if not all(needed):
        return None
    store = S3Store(
        settings.s3_endpoint or "",
        settings.s3_bucket or "",
        settings.s3_access_key or "",
        settings.s3_secret_key or "",
        settings.s3_region,
    )
    cloud = OvhCloud(
        settings.ovh_endpoint,
        settings.ovh_application_key or "",
        settings.ovh_application_secret or "",
        settings.ovh_consumer_key or "",
        settings.ovh_project_id or "",
        settings.ovh_region,
        settings.ovh_flavor_id or "",
        settings.ovh_image_id or "",
    )
    return Backend(cloud, store)


def estimate(minutes: int, eur_per_hour: float) -> float:
    return round((minutes + BOOT_MINUTES) / 60 * eur_per_hour, 4)


def cost(active_at: datetime | None, ended_at: datetime, eur_per_hour: float) -> float:
    """Temps d'instance active × prix (une minute facturée au moins, comme chez OVH)."""
    if active_at is None:
        return 0.0
    seconds = max(60.0, (ended_at - active_at).total_seconds())
    return round(seconds / 3600 * eur_per_hour, 4)


def month_spent(session: Session, now: datetime | None = None) -> float:
    """Dépense du mois en cours : coûts connus + estimations des tâches en cours."""
    now = now or datetime.now(UTC)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    done = session.scalar(
        select(func.coalesce(func.sum(CloudJob.cost_eur), 0.0)).where(
            CloudJob.created_at >= start, CloudJob.cost_eur.is_not(None)
        )
    )
    running = session.scalar(
        select(func.coalesce(func.sum(CloudJob.estimate_eur), 0.0)).where(
            CloudJob.created_at >= start, CloudJob.status.in_(ACTIVE)
        )
    )
    return round(float(done or 0) + float(running or 0), 4)


def _safe_name(name: str) -> str:
    base = PurePosixPath(name.replace("\\", "/")).name
    if not base or base in (".", "..") or len(base) > 100:
        raise ValueError(f"Nom de fichier refusé : {name!r}")
    return base


def pack(files: dict[str, bytes]) -> bytes:
    """Archive tar.gz des fichiers d'entrée, à plat (noms nettoyés)."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(_safe_name(name))
            info.size = len(data)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


def start_job(
    session: Session,
    user: User,
    settings: Settings,
    *,
    script: str,
    minutes: int,
    packages: list[str],
) -> CloudJob:
    """Vérifie les plafonds et enregistre la tâche (lancée ensuite par `run_job`)."""
    if not user.is_admin:
        raise PermissionError("Réservé à l'administrateur.")
    if backend(settings) is None:
        raise CloudError("Instances OVH non configurées (CLOUD_PROVIDER et clés dans .env).")
    if not 1 <= minutes <= settings.cloud_max_minutes:
        raise CloudError(f"Durée entre 1 et {settings.cloud_max_minutes} minutes.")
    unknown = [p for p in packages if p not in PACKAGES]
    if unknown:
        raise CloudError(f"Paquets non autorisés : {', '.join(unknown)}.")
    running = session.scalar(
        select(func.count()).select_from(CloudJob).where(CloudJob.status.in_(ACTIVE))
    )
    if (running or 0) >= settings.cloud_max_running:
        raise CloudError("Trop d'instances en cours : attends la fin d'une tâche.")
    price = settings.ovh_flavor_eur_per_hour
    planned = estimate(minutes, price)
    if month_spent(session) + planned > settings.cloud_monthly_cap_eur:
        raise CloudError(
            f"Plafond du mois atteint ({settings.cloud_monthly_cap_eur:.2f} € HT) : tâche refusée."
        )
    job = CloudJob(
        user_id=user.id,
        script=script,
        minutes=minutes,
        packages=packages,
        eur_per_hour=price,
        estimate_eur=planned,
    )
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


def _keys(job_id: int) -> tuple[str, str, str]:
    return f"jobs/{job_id}/script.py", f"jobs/{job_id}/inputs.tar.gz", result_key(job_id)


async def _cleanup(be: Backend, job_id: int) -> None:
    for key in _keys(job_id):
        try:
            await be.store.delete(key)
        except Exception:  # noqa: BLE001 : le nettoyage ne doit pas masquer le résultat
            logger.warning("Objet %s non supprimé", key)


async def run_job(
    job_id: int,
    factory: Callable[[], Session],
    be: Backend,
    files: dict[str, bytes] | None = None,
    poll_seconds: float = 10.0,
) -> None:
    """Déroule la tâche jusqu'au bout ; l'instance est supprimée quoi qu'il arrive."""
    with factory() as session:
        job = session.get(CloudJob, job_id)
        if job is None or job.status != "pending":
            return
        script, minutes, packages = job.script, job.minutes, list(job.packages)
        job.status = "creating"
        session.commit()
    script_key, inputs_key, out_key = _keys(job_id)
    life = (minutes + GRACE_MINUTES) * 60
    instance_id: str | None = None
    active_at: datetime | None = None
    result: dict[str, object] | None = None
    error: str | None = None
    try:
        await be.store.put(script_key, script.encode())
        inputs_url = None
        if files:
            await be.store.put(inputs_key, pack(files))
            inputs_url = be.store.link("GET", inputs_key, life)
        data = user_data(
            script_url=be.store.link("GET", script_key, life),
            inputs_url=inputs_url,
            result_url=be.store.link("PUT", out_key, life),
            minutes=minutes,
            packages=packages,
        )
        instance_id = await be.cloud.create(f"{PREFIX}{job_id}", data)
        with factory() as session:
            job = session.get(CloudJob, job_id)
            assert job is not None
            job.instance_id, job.status = instance_id, "running"
            session.commit()
        deadline = datetime.now(UTC) + timedelta(seconds=life)
        while datetime.now(UTC) < deadline:
            inst = await be.cloud.get(instance_id)
            if inst is not None and inst.status == "ACTIVE" and active_at is None:
                active_at = datetime.now(UTC)
                with factory() as session:
                    job = session.get(CloudJob, job_id)
                    assert job is not None
                    job.active_at = active_at
                    session.commit()
            raw = await be.store.get(out_key)
            if raw is not None:
                result = json.loads(raw)
                break
            if inst is None or inst.status in ("ERROR", "DELETED"):
                error = "L'instance a disparu ou est en erreur chez OVH."
                break
            if inst.status == "SHUTOFF":
                # Éteinte : laisse au résultat le temps d'arriver, une dernière fois.
                await asyncio.sleep(poll_seconds)
                raw = await be.store.get(out_key)
                result = json.loads(raw) if raw is not None else None
                if result is None:
                    error = "L'instance s'est arrêtée sans renvoyer de résultat."
                break
            await asyncio.sleep(poll_seconds)
        else:
            error = "Temps dépassé : instance arrêtée."
    except (CloudError, ValueError) as exc:
        error = str(exc)
    except Exception as exc:  # noqa: BLE001 : toute panne doit finir par supprimer l'instance
        logger.exception("Tâche cloud %s", job_id)
        error = f"Erreur inattendue : {exc}"
    finally:
        if instance_id is not None:
            try:
                await be.cloud.delete(instance_id)
            except Exception:  # noqa: BLE001 : le ramasse-miettes réessaiera
                logger.warning(
                    "Instance %s non supprimée : le ramasse-miettes réessaiera", instance_id
                )
        await _cleanup(be, job_id)
        ended = datetime.now(UTC)
        with factory() as session:
            job = session.get(CloudJob, job_id)
            if job is not None:
                job.ended_at = ended
                job.cost_eur = cost(active_at, ended, job.eur_per_hour)
                job.result = result
                job.error = error or (result or {}).get("error") or None  # type: ignore[assignment]
                job.status = "done" if result is not None and not error else "failed"
                session.commit()


async def reap(factory: Callable[[], Session], be: Backend, now: datetime | None = None) -> int:
    """Supprime les instances « cursus-job-* » de trop : tâche finie, inconnue, ou trop vieille.
    Renvoie le nombre d'instances supprimées."""
    now = now or datetime.now(UTC)
    removed = 0
    for inst in await be.cloud.list():
        if not inst.name.startswith(PREFIX):
            continue
        try:
            job_id = int(inst.name[len(PREFIX) :])
        except ValueError:
            continue
        with factory() as session:
            job = session.get(CloudJob, job_id)
            created = job.created_at if job is not None else inst.created
            if created is not None and created.tzinfo is None:
                created = created.replace(tzinfo=UTC)
            limit = timedelta(minutes=(job.minutes if job else 0) + GRACE_MINUTES + BOOT_MINUTES)
            too_old = created is None or now - created > limit
            finished = job is None or job.status not in ACTIVE
            if not (finished or too_old):
                continue
            await be.cloud.delete(inst.id)
            removed += 1
            if job is not None and job.status in ACTIVE:
                job.status = "failed"
                job.error = "Arrêtée par le ramasse-miettes (trop longue)."
                job.ended_at = now
                active = job.active_at
                if active is not None and active.tzinfo is None:
                    active = active.replace(tzinfo=UTC)
                job.cost_eur = cost(active or created, now, job.eur_per_hour)
                session.commit()
    return removed
