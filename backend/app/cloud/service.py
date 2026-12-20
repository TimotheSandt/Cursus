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
import re
import secrets
import tarfile
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import PurePosixPath

import httpx2
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.auth import crypto
from app.cloud.bootstrap import PACKAGES, gpu_user_data, user_data
from app.cloud.fake import FakeCloud, result_key
from app.cloud.ovh import Cloud, CloudError, OvhCloud
from app.cloud.s3 import MemoryStore, ObjectStore, S3Store
from app.config import Settings
from app.models import AIConnection, AIRole, CloudJob, User

logger = logging.getLogger("cursus.cloud")

PREFIX = "cursus-job-"
GPU_PREFIX = "cursus-gpu-"
# Démarrage d'une session GPU (pilotes, téléchargement du modèle, chargement) : au plus.
GPU_MAX_MISSES = 4
GPU_START_MINUTES = 45
HF_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
GPU_LABEL = "Session GPU OVH"
# Démarrage et extinction comptés dans l'estimation (minutes).
BOOT_MINUTES = 3
# Marge du ramasse-miettes au-delà de la durée prévue (minutes).
GRACE_MINUTES = 15
ACTIVE = ("pending", "creating", "running", "stopping")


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
        gpu_flavor_id=settings.ovh_gpu_flavor_id or "",
        gpu_image_id=settings.ovh_gpu_image_id or "",
    )
    return Backend(cloud, store)


def gpu_ready(settings: Settings) -> bool:
    if backend(settings) is None:
        return False
    return settings.cloud_provider == "fake" or bool(
        settings.ovh_gpu_flavor_id and settings.ovh_gpu_image_id
    )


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
    total = session.scalar(
        select(
            func.coalesce(func.sum(func.coalesce(CloudJob.cost_eur, CloudJob.estimate_eur)), 0.0)
        ).where(CloudJob.created_at >= start)
    )
    return round(float(total or 0), 4)


def _safe_name(name: str) -> str:
    base = PurePosixPath(name.replace("\\", "/")).name
    if not base or base in (".", "..") or len(base) > 100:
        raise ValueError(f"Nom de fichier refusé : {name!r}")
    return base


def pack(files: dict[str, bytes]) -> bytes:
    """Archive tar.gz des fichiers d'entrée, à plat (noms nettoyés, sans doublon)."""
    names = [_safe_name(n) for n in files]
    if len(set(names)) != len(names):
        raise ValueError("Deux fichiers portent le même nom une fois les dossiers retirés.")
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for name, data in zip(names, files.values(), strict=True):
            info = tarfile.TarInfo(name)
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


def _result(raw: bytes) -> dict[str, object]:
    """Résultat renvoyé par l'instance ; ValueError s'il n'a pas la forme attendue."""
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Résultat illisible renvoyé par l'instance.")
    files = data.get("files")
    return {
        "exit_code": data.get("exit_code") if isinstance(data.get("exit_code"), int) else -1,
        "stdout": str(data.get("stdout", ""))[:100_000],
        "stderr": str(data.get("stderr", ""))[:100_000],
        "error": str(data.get("error", ""))[:2000],
        "files": {str(k): str(v) for k, v in files.items()} if isinstance(files, dict) else {},
    }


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
    created_at: datetime | None = None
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
        created_at = datetime.now(UTC)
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
                result = _result(raw)
                break
            if inst is None or inst.status in ("ERROR", "DELETED"):
                error = "L'instance a disparu ou est en erreur chez OVH."
                break
            if inst.status == "SHUTOFF":
                # Éteinte : laisse au résultat le temps d'arriver, une dernière fois.
                await asyncio.sleep(poll_seconds)
                raw = await be.store.get(out_key)
                result = _result(raw) if raw is not None else None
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
                # Instance créée mais jamais vue active : facturée quand même (une minute au
                # moins, depuis sa création).
                job.cost_eur = cost(active_at or created_at, ended, job.eur_per_hour)
                job.result = result
                reported = (result or {}).get("error")
                job.error = error or (reported if isinstance(reported, str) and reported else None)
                job.status = "done" if result is not None and not error else "failed"
                session.commit()


async def reap(factory: Callable[[], Session], be: Backend, now: datetime | None = None) -> int:
    """Supprime les instances « cursus-job-* » de trop : tâche finie, inconnue, ou trop vieille.
    Renvoie le nombre d'instances supprimées."""
    now = now or datetime.now(UTC)
    removed = 0
    instances = await be.cloud.list()
    listed = {i.name for i in instances}
    # Tâches restées « en cours » en base sans instance (API redémarrée avant le lancement,
    # instance déjà supprimée…) : marquées en échec une fois leur délai passé.
    with factory() as session:
        for ghost in session.scalars(select(CloudJob).where(CloudJob.status.in_(ACTIVE))).all():
            ghost_prefix = GPU_PREFIX if ghost.purpose == "gpu" else PREFIX
            if f"{ghost_prefix}{ghost.id}" in listed:
                continue
            born = ghost.created_at
            if born.tzinfo is None:
                born = born.replace(tzinfo=UTC)
            boot = GPU_START_MINUTES if ghost.purpose == "gpu" else BOOT_MINUTES
            if now - born <= timedelta(minutes=ghost.minutes + GRACE_MINUTES + boot):
                continue
            ghost.status = "failed"
            ghost.error = (
                ghost.error or "Tâche interrompue (serveur redémarré ou instance disparue)."
            )
            ghost.ended_at = now
            if ghost.cost_eur is None:
                ghost.cost_eur = ghost.estimate_eur if ghost.instance_id else 0.0
        session.commit()
        # Connexions « Session GPU OVH » restées après la fin d'une session (API redémarrée
        # pendant le nettoyage…) : retirées, que l'instance soit encore listée ou non.
        for left in session.scalars(
            select(CloudJob).where(
                CloudJob.connection_id.is_not(None), CloudJob.status.not_in(ACTIVE)
            )
        ).all():
            assert left.connection_id is not None
            remove_connection(session, left.connection_id)
            left.connection_id = None
        session.commit()
    for inst in instances:
        prefix = next((p for p in (PREFIX, GPU_PREFIX) if inst.name.startswith(p)), None)
        if prefix is None:
            continue
        try:
            job_id = int(inst.name[len(prefix) :])
        except ValueError:
            continue
        with factory() as session:
            job = session.get(CloudJob, job_id)
            created = job.created_at if job is not None else inst.created
            if created is not None and created.tzinfo is None:
                created = created.replace(tzinfo=UTC)
            start = GPU_START_MINUTES if prefix == GPU_PREFIX else BOOT_MINUTES
            limit = timedelta(minutes=(job.minutes if job else 0) + GRACE_MINUTES + start)
            too_old = created is None or now - created > limit
            finished = job is None or job.status not in ACTIVE
            # Éteinte mais encore facturée par OVH : une session GPU éteinte ne servira plus.
            off = inst.status == "SHUTOFF" and prefix == GPU_PREFIX
            if not (finished or too_old or off):
                continue
            await be.cloud.delete(inst.id)
            removed += 1
            if job is not None and job.status in ACTIVE:
                job.status = "failed"
                job.error = (
                    "Instance GPU éteinte : supprimée par le ramasse-miettes."
                    if off and not too_old
                    else "Arrêtée par le ramasse-miettes (trop longue)."
                )
                job.ended_at = now
                active = job.active_at
                if active is not None and active.tzinfo is None:
                    active = active.replace(tzinfo=UTC)
                job.cost_eur = cost(active or created, now, job.eur_per_hour)
                session.commit()
            if job is not None and job.connection_id is not None:
                remove_connection(session, job.connection_id)
                job.connection_id = None
                session.commit()
    return removed


# --- Session GPU réservée (GPU-02) ---------------------------------------------------------


def gpu_estimate(hours: int, eur_per_hour: float) -> float:
    """Durée réservée + démarrage (environ 30 min, payé lui aussi)."""
    return round((hours + 0.5) * eur_per_hour, 2)


def start_gpu(
    session: Session, user: User, settings: Settings, *, model: str, hours: int
) -> CloudJob:
    if not user.is_admin:
        raise PermissionError("Réservé à l'administrateur.")
    if not gpu_ready(settings):
        raise CloudError("Session GPU non configurée (OVH_GPU_FLAVOR_ID, OVH_GPU_IMAGE_ID).")
    if not settings.secret_key:
        raise CloudError("SECRET_KEY manquante : impossible de garder la clé de la session.")
    if not HF_REPO.match(model):
        raise CloudError("Modèle attendu sous la forme « organisation/nom » (Hugging Face).")
    if not 1 <= hours <= settings.gpu_max_hours:
        raise CloudError(f"Durée entre 1 et {settings.gpu_max_hours} heures.")
    busy = session.scalar(
        select(func.count())
        .select_from(CloudJob)
        .where(CloudJob.purpose == "gpu", CloudJob.status.in_(ACTIVE))
    )
    if busy:
        raise CloudError("Une session GPU est déjà en cours.")
    price = settings.ovh_gpu_eur_per_hour
    planned = gpu_estimate(hours, price)
    if month_spent(session) + planned > settings.cloud_monthly_cap_eur:
        raise CloudError(
            f"Plafond du mois atteint ({settings.cloud_monthly_cap_eur:.2f} € HT) : "
            f"cette session coûterait jusqu'à {planned:.2f} € HT."
        )
    job = CloudJob(
        user_id=user.id,
        purpose="gpu",
        script="",
        minutes=hours * 60,
        packages=[],
        eur_per_hour=price,
        estimate_eur=planned,
        model=model,
        secret=crypto.encrypt(settings.secret_key, secrets.token_urlsafe(32)),
    )
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


def served_name(model: str) -> str:
    return model.rsplit("/", 1)[-1]


async def probe_http(endpoint: str, key: str) -> bool:
    """Le serveur du modèle répond-il (GET /models avec la clé) ?"""
    try:
        async with httpx2.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{endpoint}/models", headers={"Authorization": f"Bearer {key}"}
            )
        return response.status_code == 200
    except httpx2.HTTPError:
        return False


async def fake_probe(endpoint: str, key: str) -> bool:
    """Simulation : le « modèle » répond tout de suite (aucune instance réelle)."""
    return True


async def run_gpu(
    job_id: int,
    factory: Callable[[], Session],
    be: Backend,
    settings: Settings,
    probe: Callable[[str, str], Awaitable[bool]] = probe_http,
    poll_seconds: float = 15.0,
) -> None:
    """Crée l'instance, attend que le modèle réponde, ajoute la connexion d'IA « Session GPU
    OVH » au compte, puis supprime tout à la fin de la durée ou sur demande d'arrêt."""
    with factory() as session:
        job = session.get(CloudJob, job_id)
        if job is not None and job.status == "stopping" and job.instance_id is None:
            # Arrêtée avant même d'avoir démarré : rien n'a été créé ni facturé.
            job.status, job.ended_at, job.cost_eur = "done", datetime.now(UTC), 0.0
            session.commit()
            return
        if job is None or job.status != "pending" or not job.model or not job.secret:
            return
        model, hours, user_id = job.model, job.minutes // 60, job.user_id
        key = crypto.decrypt(settings.secret_key, job.secret)
        job.status = "creating"
        session.commit()
    instance_id: str | None = None
    created_at: datetime | None = None
    active_at: datetime | None = None
    error: str | None = None
    connection_id: int | None = None
    try:
        data = gpu_user_data(
            model=model,
            served_name=served_name(model),
            api_key=key,
            hours=hours,
            hf_token=settings.hf_token,
        )
        instance_id = await be.cloud.create(f"{GPU_PREFIX}{job_id}", data, gpu=True)
        created_at = datetime.now(UTC)
        with factory() as session:
            job = session.get(CloudJob, job_id)
            assert job is not None
            job.instance_id = instance_id
            session.commit()
        start_deadline = datetime.now(UTC) + timedelta(minutes=GPU_START_MINUTES)
        endpoint: str | None = None
        stopped = False
        misses = 0
        while datetime.now(UTC) < start_deadline:
            if _stopping(factory, job_id):
                stopped = True
                break
            try:
                inst = await be.cloud.get(instance_id)
            except CloudError:
                inst = None
            if inst is None:
                # Panne passagère de l'API d'OVH : on réessaie quelques fois avant d'abandonner.
                misses += 1
                if misses >= GPU_MAX_MISSES:
                    raise CloudError("L'instance GPU est introuvable chez OVH.")
                await asyncio.sleep(poll_seconds)
                continue
            misses = 0
            if inst.status in ("ERROR", "DELETED", "SHUTOFF"):
                raise CloudError("L'instance GPU s'est arrêtée ou est en erreur chez OVH.")
            if inst.status == "ACTIVE" and active_at is None:
                active_at = datetime.now(UTC)
                with factory() as session:
                    job = session.get(CloudJob, job_id)
                    assert job is not None
                    job.active_at = active_at
                    session.commit()
            if inst.status == "ACTIVE" and inst.ip and endpoint is None:
                endpoint = f"https://{inst.ip.replace('.', '-')}.sslip.io/v1"
            if endpoint and await probe(endpoint, key):
                break
            await asyncio.sleep(poll_seconds)
        else:
            raise CloudError("Le modèle n'a pas démarré à temps (45 min) : session arrêtée.")
        if stopped:
            return
        assert endpoint is not None
        with factory() as session:
            job = session.get(CloudJob, job_id)
            if job is None or job.status == "stopping":
                return
            conn = AIConnection(
                user_id=user_id,
                kind="openai_compatible",
                label=GPU_LABEL,
                model=served_name(model),
                base_url=endpoint,
                secret=crypto.encrypt(settings.secret_key, key),
            )
            session.add(conn)
            session.flush()
            connection_id = conn.id
            job.endpoint, job.connection_id, job.status = endpoint, conn.id, "running"
            session.commit()
        end = (active_at or datetime.now(UTC)) + timedelta(hours=hours)
        while datetime.now(UTC) < end:
            with factory() as session:
                job = session.get(CloudJob, job_id)
                if job is None or job.status == "stopping":
                    break
            await asyncio.sleep(poll_seconds)
    except (CloudError, ValueError) as exc:
        error = str(exc)
    except Exception as exc:  # noqa: BLE001 : toute panne doit finir par supprimer l'instance
        logger.exception("Session GPU %s", job_id)
        error = f"Erreur inattendue : {exc}"
    finally:
        if instance_id is not None:
            try:
                await be.cloud.delete(instance_id)
            except Exception:  # noqa: BLE001 : le ramasse-miettes réessaiera
                logger.warning("Instance GPU %s non supprimée", instance_id)
        ended = datetime.now(UTC)
        with factory() as session:
            if connection_id is not None:
                remove_connection(session, connection_id)
            job = session.get(CloudJob, job_id)
            if job is not None:
                job.connection_id = None
                job.ended_at = ended
                job.cost_eur = cost(active_at or created_at, ended, job.eur_per_hour)
                job.error = error
                job.status = "failed" if error else "done"
                session.commit()


def remove_connection(session: Session, connection_id: int) -> None:
    """Retire la connexion de la session (et les rôles qui la visaient)."""
    conn = session.get(AIConnection, connection_id)
    if conn is None:
        return
    for role in session.scalars(select(AIRole).where(AIRole.connection_id == connection_id)):
        session.delete(role)
    session.flush()
    session.delete(conn)
    session.commit()


def _stopping(factory: Callable[[], Session], job_id: int) -> bool:
    with factory() as session:
        job = session.get(CloudJob, job_id)
        return job is None or job.status == "stopping"


def stop_gpu(session: Session, job: CloudJob) -> None:
    """Demande l'arrêt, en une seule requête conditionnelle : une session qui vient de finir
    n'est pas remise à « stopping »."""
    result = session.execute(
        update(CloudJob)
        .where(
            CloudJob.id == job.id,
            CloudJob.purpose == "gpu",
            CloudJob.status.in_(("pending", "creating", "running")),
        )
        .values(status="stopping")
    )
    changed = getattr(result, "rowcount", 0)
    session.commit()
    session.refresh(job)
    if not changed:
        raise CloudError("Cette session n'est pas en cours.")
