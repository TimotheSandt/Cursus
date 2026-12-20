"""Routes des instances OVH jetables (INS-*), réservées à l'administrateur."""

import base64
import binascii
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.routes import UserDep
from app.cloud import service
from app.cloud.bootstrap import PACKAGES
from app.cloud.ovh import CloudError
from app.config import Settings, get_settings
from app.db import get_session, get_session_factory
from app.models import CloudJob, User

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


class CloudOut(BaseModel):
    provider: str
    ready: bool
    region: str
    eur_per_hour: float
    month_spent_eur: float
    monthly_cap_eur: float
    max_minutes: int
    packages: list[str]
    gpu_ready: bool
    gpu_eur_per_hour: float
    gpu_max_hours: int
    jobs: list[JobOut]


class FileIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    content_base64: str


class JobIn(BaseModel):
    script: str = Field(min_length=1, max_length=100_000)
    minutes: int = Field(ge=1, le=120)
    packages: list[str] = Field(default_factory=list, max_length=10)
    files: list[FileIn] = Field(default_factory=list, max_length=20)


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
    )


@router.get("", response_model=CloudOut)
def overview(user: AdminDep, session: SessionDep, settings: SettingsDep) -> CloudOut:
    jobs = session.scalars(
        select(CloudJob).where(CloudJob.user_id == user.id).order_by(CloudJob.id.desc()).limit(20)
    ).all()
    return CloudOut(
        provider=settings.cloud_provider,
        ready=service.backend(settings) is not None,
        region=settings.ovh_region,
        eur_per_hour=settings.ovh_flavor_eur_per_hour,
        month_spent_eur=service.month_spent(session),
        monthly_cap_eur=settings.cloud_monthly_cap_eur,
        max_minutes=settings.cloud_max_minutes,
        packages=sorted(PACKAGES),
        gpu_ready=service.gpu_ready(settings),
        gpu_eur_per_hour=settings.ovh_gpu_eur_per_hour,
        gpu_max_hours=settings.gpu_max_hours,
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
    model: str = Field(min_length=3, max_length=200)
    hours: int = Field(ge=1, le=24)


@router.post("/gpu", response_model=JobOut, status_code=202)
def start_gpu(
    body: GpuIn,
    user: AdminDep,
    session: SessionDep,
    settings: SettingsDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> JobOut:
    try:
        job = service.start_gpu(session, user, settings, model=body.model, hours=body.hours)
    except CloudError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    be = service.backend(settings)
    assert be is not None
    probe = service.fake_probe if settings.cloud_provider == "fake" else service.probe_http
    background.add_task(service.run_gpu, job.id, factory, be, settings, probe)
    return _out(job)


@router.post("/jobs/{job_id}/stop", response_model=JobOut)
def stop(job_id: int, user: AdminDep, session: SessionDep) -> JobOut:
    job = session.get(CloudJob, job_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Tâche introuvable")
    try:
        service.stop_gpu(session, job)
    except CloudError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _out(job)
