"""Routes des instances OVH jetables (INS-*), réservées à l'administrateur."""

import base64
import binascii
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.routes import UserDep
from app.cloud import catalog, service
from app.cloud.bootstrap import GPU_PACKAGES, GPU_SETUP_MINUTES, PACKAGES
from app.cloud.ovh import CloudError
from app.config import Settings, get_settings
from app.db import get_session, get_session_factory
from app.models import AIConnection, CloudJob, User

router = APIRouter(prefix="/api/cloud", tags=["cloud"])
SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
FactoryDep = Annotated[Callable[[], Session], Depends(get_session_factory)]


def _admin(user: UserDep) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Réservé à l'administrateur.")
    return user


AdminDep = Annotated[User, Depends(_admin)]


class JobOut(BaseModel):
    id: int
    purpose: str
    status: str
    model: str | None
    endpoint: str | None
    minutes: int
    packages: list[str]
    estimate_eur: float
    cost_eur: float | None
    error: str | None
    created_at: datetime
    ended_at: datetime | None
    script: str
    result: dict[str, Any] | None
    flavor: str | None
    start_minutes: int
    connection_id: int | None
    origin: str
    reason: str | None


class FlavorOut(BaseModel):
    name: str
    label: str
    vram_gb: int
    eur_per_hour: float
    allowed: bool


class ModelOut(BaseModel):
    repo: str
    label: str
    params_b: float
    weights_gb: float
    need_gb: int
    start_minutes: int


class CloudOut(BaseModel):
    provider: str
    ready: bool
    region: str
    eur_per_hour: float
    month_spent_eur: float
    monthly_cap_eur: float
    max_minutes: int
    packages: list[str]
    # Paquets en plus sur une instance GPU (calcul en parallèle).
    gpu_packages: list[str]
    gpu_setup_minutes: int
    gpu_ready: bool
    gpu_max_hours: int
    gpu_flavors: list[FlavorOut]
    gpu_models: list[ModelOut]
    prices_date: str
    auto_approve: bool
    auto_max_eur: float
    jobs: list[JobOut]


class FileIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    content_base64: str


class JobIn(BaseModel):
    script: str = Field(min_length=1, max_length=100_000)
    minutes: int = Field(ge=1, le=120)
    packages: list[str] = Field(default_factory=list, max_length=10)
    files: list[FileIn] = Field(default_factory=list, max_length=20)
    # Instance GPU (nom OVH autorisé) pour un calcul en parallèle ; absent : CPU.
    gpu_flavor: str | None = Field(default=None, max_length=40)


def _out(job: CloudJob) -> JobOut:
    return JobOut(
        id=job.id,
        purpose=job.purpose,
        status=job.status,
        model=job.model,
        endpoint=job.endpoint,
        minutes=job.minutes,
        packages=list(job.packages),
        estimate_eur=job.estimate_eur,
        cost_eur=job.cost_eur,
        error=job.error,
        created_at=job.created_at,
        ended_at=job.ended_at,
        script=job.script,
        result=job.result,
        flavor=job.flavor,
        start_minutes=job.start_minutes,
        connection_id=job.connection_id,
        origin=job.origin,
        reason=job.reason,
    )


@router.get("", response_model=CloudOut)
def overview(user: AdminDep, session: SessionDep, settings: SettingsDep) -> CloudOut:
    jobs = session.scalars(
        select(CloudJob).where(CloudJob.user_id == user.id).order_by(CloudJob.id.desc()).limit(20)
    ).all()
    prefs = service.preferences(session, user)
    allowed = service.allowed_flavors(prefs)
    return CloudOut(
        provider=settings.cloud_provider,
        ready=service.backend(settings) is not None,
        region=settings.ovh_region,
        eur_per_hour=settings.ovh_flavor_eur_per_hour,
        month_spent_eur=service.month_spent(session),
        monthly_cap_eur=settings.cloud_monthly_cap_eur,
        max_minutes=settings.cloud_max_minutes,
        packages=sorted(PACKAGES),
        gpu_packages=sorted(GPU_PACKAGES),
        gpu_setup_minutes=GPU_SETUP_MINUTES,
        gpu_ready=service.gpu_ready(settings),
        gpu_max_hours=settings.gpu_max_hours,
        gpu_flavors=[
            FlavorOut(
                name=f.name,
                label=f.label,
                vram_gb=f.vram_gb,
                eur_per_hour=f.eur_per_hour,
                allowed=f.name in allowed,
            )
            for f in catalog.FLAVORS
        ],
        gpu_models=[
            ModelOut(
                repo=m.repo,
                label=m.label,
                params_b=m.params_b,
                weights_gb=m.weights_gb,
                need_gb=catalog.need_gb(m.weights_gb),
                start_minutes=catalog.startup_minutes(m.weights_gb),
            )
            for m in catalog.MODELS
        ],
        prices_date=catalog.PRICES_DATE,
        auto_approve=prefs.cloud_auto_approve,
        auto_max_eur=prefs.cloud_auto_max_eur,
        jobs=[_out(j) for j in jobs],
    )


@router.post("/jobs", response_model=JobOut, status_code=202)
def create_job(
    body: JobIn,
    user: AdminDep,
    session: SessionDep,
    settings: SettingsDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> JobOut:
    try:
        files = {f.name: base64.b64decode(f.content_base64, validate=True) for f in body.files}
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Fichier mal encodé (base64).") from exc
    if sum(len(d) for d in files.values()) > 20_000_000:
        raise HTTPException(status_code=413, detail="Fichiers trop lourds (20 Mo au plus).")
    try:
        service.pack(files)
        job = service.start_job(
            session,
            user,
            settings,
            script=body.script,
            minutes=body.minutes,
            packages=body.packages,
            gpu_flavor=body.gpu_flavor,
        )
    except (CloudError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    be = service.backend(settings)
    assert be is not None
    background.add_task(service.run_job, job.id, factory, be, files)
    return _out(job)


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int, user: AdminDep, session: SessionDep) -> JobOut:
    job = session.get(CloudJob, job_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Tâche introuvable")
    return _out(job)


class GpuIn(BaseModel):
    connection_id: int
    # Absent : la durée enregistrée dans la connexion.
    hours: int | None = Field(default=None, ge=1, le=24)


def _gpu_connection(session: Session, user: User, connection_id: int) -> AIConnection:
    conn = session.get(AIConnection, connection_id)
    if conn is None or conn.user_id != user.id or conn.kind != "ovh_gpu":
        raise HTTPException(status_code=404, detail="Connexion GPU introuvable")
    return conn


async def _plan(session: Session, user: User, model: str, flavor: str) -> service.GpuPlan:
    weights = await service.model_weights(model) if catalog.HF_REPO.match(model) else None
    prefs = service.preferences(session, user)
    return service.gpu_plan(model, weights, flavor, service.allowed_flavors(prefs))


class PlanOut(BaseModel):
    model: str
    weights_gb: float | None
    need_gb: int | None
    flavor: str | None
    flavor_label: str | None
    auto: bool
    eur_per_hour: float | None
    start_minutes: int
    start_eur: float | None
    error: str | None


def _plan_out(plan: service.GpuPlan) -> PlanOut:
    f = plan.flavor
    return PlanOut(
        model=plan.model,
        weights_gb=plan.weights_gb,
        need_gb=plan.need_gb,
        flavor=f.name if f else None,
        flavor_label=f.label if f else None,
        auto=plan.auto,
        eur_per_hour=f.eur_per_hour if f else None,
        start_minutes=plan.start_minutes,
        start_eur=plan.start_eur,
        error=plan.error,
    )


@router.get("/gpu/plan", response_model=PlanOut)
async def gpu_plan(
    user: AdminDep,
    session: SessionDep,
    model: Annotated[str, Query(min_length=3, max_length=200)],
    flavor: Annotated[str, Query(max_length=40)] = "auto",
) -> PlanOut:
    """Taille du modèle, GPU retenu, prix à l'heure et démarrage estimé."""
    return _plan_out(await _plan(session, user, model, flavor))


@router.post("/gpu", response_model=JobOut, status_code=202)
async def start_gpu(
    body: GpuIn,
    user: AdminDep,
    session: SessionDep,
    settings: SettingsDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> JobOut:
    """Lance à la main la session de la connexion « ovh_gpu »."""
    conn = _gpu_connection(session, user, body.connection_id)
    options = dict(conn.options or {})
    hours = body.hours or int(options.get("hours") or 1)
    if hours > settings.gpu_max_hours:  # avant de lire la taille sur Hugging Face
        raise HTTPException(
            status_code=409, detail=f"Durée entre 1 et {settings.gpu_max_hours} heures."
        )
    plan = await _plan(session, user, conn.model, str(options.get("flavor") or "auto"))
    try:
        job = service.request_gpu(session, user, settings, conn, plan, hours=hours)
    except CloudError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    be = service.backend(settings)
    assert be is not None
    background.add_task(service.run_gpu, job.id, factory, be, settings, service.probe_for(settings))
    return _out(job)


@router.post("/jobs/{job_id}/approve", response_model=JobOut)
def approve(
    job_id: int,
    user: AdminDep,
    session: SessionDep,
    settings: SettingsDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> JobOut:
    """Valide une instance demandée par une IA, puis la lance."""
    job = _own(session, user, job_id)
    try:
        service.approve(session, settings, job)
    except CloudError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    be = service.backend(settings)
    if be is None:
        raise HTTPException(status_code=409, detail="Instances OVH non configurées.")
    if job.purpose == "gpu":
        background.add_task(
            service.run_gpu, job.id, factory, be, settings, service.probe_for(settings)
        )
    else:
        background.add_task(service.run_job, job.id, factory, be)
    return _out(job)


@router.post("/jobs/{job_id}/reject", response_model=JobOut)
def reject(job_id: int, user: AdminDep, session: SessionDep) -> JobOut:
    job = _own(session, user, job_id)
    try:
        service.reject(session, job)
    except CloudError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _out(job)


@router.get("/proposals", response_model=list[JobOut])
def proposals(user: AdminDep, session: SessionDep) -> list[JobOut]:
    """Demandes des IA qui attendent la validation (bandeau de l'interface)."""
    jobs = session.scalars(
        select(CloudJob)
        .where(CloudJob.user_id == user.id, CloudJob.status == service.PROPOSED)
        .order_by(CloudJob.id)
    ).all()
    return [_out(j) for j in jobs]


class PreferencesIn(BaseModel):
    gpu_flavors: list[str] = Field(max_length=len(catalog.FLAVOR_NAMES))
    auto_approve: bool
    auto_max_eur: float = Field(ge=0, le=1000)


@router.put("/preferences", response_model=CloudOut)
def save_preferences(
    body: PreferencesIn, user: AdminDep, session: SessionDep, settings: SettingsDep
) -> CloudOut:
    unknown = [f for f in body.gpu_flavors if f not in catalog.FLAVOR_NAMES]
    if unknown:
        raise HTTPException(status_code=422, detail=f"GPU inconnus : {', '.join(unknown)}")
    prefs = service.preferences(session, user)
    prefs.gpu_flavors = [f for f in catalog.FLAVOR_NAMES if f in body.gpu_flavors]
    prefs.cloud_auto_approve = body.auto_approve
    prefs.cloud_auto_max_eur = body.auto_max_eur
    session.commit()
    return overview(user, session, settings)


def _own(session: Session, user: User, job_id: int) -> CloudJob:
    job = session.get(CloudJob, job_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Tâche introuvable")
    return job


@router.post("/jobs/{job_id}/stop", response_model=JobOut)
def stop(job_id: int, user: AdminDep, session: SessionDep) -> JobOut:
    job = _own(session, user, job_id)
    try:
        service.stop_gpu(session, job)
    except CloudError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _out(job)
