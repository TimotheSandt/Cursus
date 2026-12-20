"""Instances OVH jetables pour les scripts de l'IA (INS-01 à 04), réservées à l'administrateur."""

import asyncio
import hashlib
import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.cloud import service
from app.cloud.bootstrap import user_data
from app.cloud.fake import SIMULATED, FakeCloud
from app.cloud.ovh import CloudError, OvhCloud, signature
from app.cloud.s3 import MemoryStore, presign
from app.config import Settings, get_settings
from app.main import app
from app.models import AIConnection, CloudJob, User


def test_presign_matches_the_aws_reference_example() -> None:
    """Exemple de la documentation AWS (« Authenticating Requests: Using Query Parameters »)."""
    url = presign(
        "GET",
        "https://examplebucket.s3.amazonaws.com/test.txt",
        access_key="AKIAIOSFODNN7EXAMPLE",
        secret_key="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
        region="us-east-1",
        expires=86400,
        now=datetime(2013, 5, 24, tzinfo=UTC),
    )
    assert url.endswith(
        "X-Amz-Signature=aeeed9bbccd4d02ee5c0109b86d86835f995330da4c265957d157751f604d404"
    )
    assert "X-Amz-Credential=AKIAIOSFODNN7EXAMPLE%2F20130524%2Fus-east-1%2Fs3%2Faws4_request" in url


def test_ovh_signature_follows_the_official_client() -> None:
    raw = "secret+consumer+GET+https://api/1.0/x++1700000000"
    assert signature("secret", "consumer", "get", "https://api/1.0/x", "", "1700000000") == (
        "$1$" + hashlib.sha1(raw.encode()).hexdigest()
    )


def test_ovh_create_follows_the_operation_then_reads_and_deletes() -> None:
    calls: list[tuple[str, str, dict[str, Any] | None, httpx2.Headers]] = []
    op_reads = iter([{"status": "running"}, {"status": "completed", "resourceId": "inst-1"}])

    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        body = json.loads(request.content) if request.content else None
        calls.append((request.method, path, body, request.headers))
        if path.endswith("/auth/time"):
            return httpx2.Response(200, json=1700000000)
        if request.method == "POST":
            return httpx2.Response(200, json={"id": "op-1"})
        if "/operation/" in path:
            return httpx2.Response(200, json=next(op_reads))
        if request.method == "DELETE":
            return httpx2.Response(200, json=None)
        if path.endswith("/instance/inst-1"):
            return httpx2.Response(
                200,
                json={
                    "id": "inst-1",
                    "name": "cursus-job-1",
                    "status": "ACTIVE",
                    "created": "2026-12-20T05:00:00Z",
                },
            )
        return httpx2.Response(404, json={"message": "?"})

    cloud = OvhCloud(
        "https://api.test/1.0",
        "ak",
        "as",
        "ck",
        "proj",
        "GRA11",
        "flavor",
        "image",
        transport=httpx2.MockTransport(handler),
        poll_seconds=0,
    )

    async def go() -> None:
        assert await cloud.create("cursus-job-1", "#!/bin/bash") == "inst-1"
        inst = await cloud.get("inst-1")
        assert inst is not None and inst.status == "ACTIVE"
        await cloud.delete("inst-1")

    asyncio.run(go())
    post = next(c for c in calls if c[0] == "POST")
    assert post[1] == "/1.0/cloud/project/proj/region/GRA11/instance"
    assert post[2] == {
        "name": "cursus-job-1",
        "billingPeriod": "hourly",
        "bulk": 1,
        "flavor": {"id": "flavor"},
        "bootFrom": {"imageId": "image"},
        "network": {"public": True},
        "userData": "#!/bin/bash",
    }
    assert post[3]["X-Ovh-Signature"].startswith("$1$")
    assert post[3]["X-Ovh-Application"] == "ak"
    assert ("DELETE", "/1.0/cloud/project/proj/instance/inst-1") in [(c[0], c[1]) for c in calls]


def test_ovh_refusal_is_a_readable_error() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/auth/time"):
            return httpx2.Response(200, json=1700000000)
        return httpx2.Response(403, json={"message": "Quota dépassé"})

    cloud = OvhCloud(
        "https://api.test/1.0",
        "a",
        "b",
        "c",
        "p",
        "r",
        "f",
        "i",
        transport=httpx2.MockTransport(handler),
    )
    with pytest.raises(CloudError, match="Quota dépassé"):
        asyncio.run(cloud.create("x", ""))


def test_user_data_cuts_the_network_of_the_script_and_refuses_without_firewall() -> None:
    data = user_data(
        script_url="https://s3/get?sig='x'",
        inputs_url=None,
        result_url="https://s3/put",
        minutes=5,
        packages=["numpy", "inconnu"],
    )
    assert data.startswith("#!/bin/bash")
    assert "iptables -A OUTPUT -m owner --uid-owner runner -j REJECT" in data
    assert "pare-feu absent : script non lancé" in data
    assert "timeout 5m runuser -u runner -- python3 /work/script.py" in data
    assert "apt-get install -y -q python3-numpy" in data and "inconnu" not in data
    assert "'https://s3/get?sig='\"'\"'x'\"'\"''" in data  # lien entre guillemets sûrs
    # Le réseau est coupé avant de lancer le script, et l'arrêt forcé est programmé d'abord.
    assert data.index("iptables -A") < data.index("timeout 5m")
    assert data.index("poweroff -f") < data.index("curl")


def test_pack_flattens_names_and_refuses_odd_ones() -> None:
    import io
    import tarfile

    raw = service.pack({"dossier/photo.jpg": b"img", "notes.txt": b"x"})
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
        assert sorted(tar.getnames()) == ["notes.txt", "photo.jpg"]
    with pytest.raises(ValueError):
        service.pack({"..": b"x"})


# Gardée avant que les tests ne remplacent `service.run_gpu`.
_REAL_RUN_GPU = service.run_gpu


@pytest.fixture
def fake_backend(monkeypatch: pytest.MonkeyPatch) -> Iterator[service.Backend]:
    store = MemoryStore({})
    be = service.Backend(FakeCloud(store), store)
    monkeypatch.setattr(service, "_fake", be)
    yield be


@pytest.fixture
def cloud_settings(anonymous_client: TestClient) -> Iterator[Settings]:
    from tests.conftest import TEST_SECRET_KEY

    settings = Settings(
        secret_key=TEST_SECRET_KEY,
        admin_email=None,
        cloud_provider="fake",
        cloud_monthly_cap_eur=1.0,
        cloud_max_minutes=15,
        cloud_max_running=2,
    )
    app.dependency_overrides[get_settings] = lambda: settings
    yield settings


def _admin_and_user(new_client: Callable[[str], TestClient]) -> tuple[TestClient, TestClient]:
    return new_client("admin@example.com"), new_client("eleve2@example.com")


def test_cloud_is_admin_only_and_runs_a_job_with_the_fake_provider(
    new_client: Callable[[str], TestClient],
    cloud_settings: Settings,
    fake_backend: service.Backend,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin, user = _admin_and_user(new_client)
    assert user.get("/api/cloud").status_code == 403
    assert (
        user.post("/api/cloud/jobs", json={"script": "print(1)", "minutes": 1}).status_code == 403
    )

    real_run = service.run_job

    async def quick(job_id: int, factory: Any, be: Any, files: Any = None) -> None:
        await real_run(job_id, factory, be, files, poll_seconds=0)

    monkeypatch.setattr(service, "run_job", quick)
    created = admin.post(
        "/api/cloud/jobs",
        json={
            "script": "print('bonjour')",
            "minutes": 2,
            "packages": ["numpy"],
            "files": [{"name": "a.txt", "content_base64": "Ymo="}],
        },
    )
    assert created.status_code == 202, created.text
    job = admin.get(f"/api/cloud/jobs/{created.json()['id']}").json()
    assert job["status"] == "done", job
    assert job["result"]["stdout"] == SIMULATED
    assert job["cost_eur"] is not None and job["cost_eur"] > 0
    cloud = fake_backend.cloud
    assert isinstance(cloud, FakeCloud)
    assert cloud.instances == {} and cloud.deleted == ["fake-1"]  # instance supprimée
    assert fake_backend.store.objects == {}  # type: ignore[attr-defined]  # objets nettoyés
    overview = admin.get("/api/cloud").json()
    assert overview["ready"] and overview["provider"] == "fake"
    assert [j["id"] for j in overview["jobs"]] == [job["id"]]
    # Un autre compte ne voit pas la tâche, même s'il devenait administrateur.
    with session_factory() as s:
        other = s.query(User).filter_by(email="eleve2@example.com").one()
        other.is_admin = True
        s.commit()
    assert user.get(f"/api/cloud/jobs/{job['id']}").status_code == 404
    assert user.get("/api/cloud").json()["jobs"] == []


def test_limits_refuse_a_job(
    new_client: Callable[[str], TestClient],
    cloud_settings: Settings,
    fake_backend: service.Backend,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin, _ = _admin_and_user(new_client)

    async def never(*_: Any, **__: Any) -> None:
        return None

    monkeypatch.setattr(service, "run_job", never)
    too_long = admin.post("/api/cloud/jobs", json={"script": "x", "minutes": 16})
    assert too_long.status_code == 409 and "Durée" in too_long.json()["detail"]
    bad = admin.post("/api/cloud/jobs", json={"script": "x", "minutes": 1, "packages": ["torch"]})
    assert bad.status_code == 409 and "torch" in bad.json()["detail"]
    # Deux tâches en cours au plus.
    for _ in range(2):
        assert admin.post("/api/cloud/jobs", json={"script": "x", "minutes": 1}).status_code == 202
    busy = admin.post("/api/cloud/jobs", json={"script": "x", "minutes": 1})
    assert busy.status_code == 409 and "Trop d'instances" in busy.json()["detail"]
    # Plafond du mois : les dépenses déjà faites comptent.
    with session_factory() as s:
        for job in s.query(CloudJob).all():
            job.status, job.cost_eur = "done", 0.999
        s.commit()
    capped = admin.post("/api/cloud/jobs", json={"script": "x", "minutes": 1})
    assert capped.status_code == 409 and "Plafond" in capped.json()["detail"]


def test_disabled_cloud_refuses_jobs(new_client: Callable[[str], TestClient]) -> None:
    admin = new_client("admin@example.com")
    assert admin.get("/api/cloud").json()["ready"] is False
    refused = admin.post("/api/cloud/jobs", json={"script": "x", "minutes": 1})
    assert refused.status_code == 409 and "non configurées" in refused.json()["detail"]


def test_reaper_deletes_stuck_and_orphan_instances(
    session_factory: sessionmaker[Session],
) -> None:
    store = MemoryStore({})
    cloud = FakeCloud(store, hang=True)
    be = service.Backend(cloud, store)
    now = datetime.now(UTC)
    with session_factory() as s:
        user = User(email="a@b.c", password_hash="x", is_admin=True)
        s.add(user)
        s.commit()
        old = CloudJob(
            user_id=user.id,
            script="x",
            minutes=5,
            packages=[],
            eur_per_hour=0.06,
            estimate_eur=0.01,
            status="running",
            created_at=now - timedelta(hours=1),
            active_at=now - timedelta(minutes=59),
        )
        fresh = CloudJob(
            user_id=user.id,
            script="x",
            minutes=5,
            packages=[],
            eur_per_hour=0.06,
            estimate_eur=0.01,
            status="running",
            created_at=now,
        )
        s.add_all([old, fresh])
        s.commit()
        ids = (old.id, fresh.id)

    async def setup() -> None:
        for job_id in ids:
            await cloud.create(f"{service.PREFIX}{job_id}", "")
        await cloud.create(f"{service.PREFIX}999", "")  # tâche inconnue : orpheline
        await cloud.create("autre-machine", "")  # pas à Cursus : jamais touchée

    asyncio.run(setup())
    assert asyncio.run(service.reap(session_factory, be, now)) == 2
    assert sorted(i.name for i in cloud.instances.values()) == [
        "autre-machine",
        f"{service.PREFIX}{ids[1]}",
    ]
    with session_factory() as s:
        stuck = s.get(CloudJob, ids[0])
        assert stuck is not None and stuck.status == "failed"
        assert stuck.error and "ramasse-miettes" in stuck.error
        assert stuck.cost_eur == pytest.approx(59 / 60 * 0.06, rel=0.01)


def test_cost_and_estimate() -> None:
    t = datetime(2026, 12, 20, tzinfo=UTC)
    assert service.cost(None, t, 1.0) == 0.0
    assert service.cost(t, t + timedelta(seconds=10), 3.6) == 0.06  # une minute au moins
    assert service.cost(t, t + timedelta(minutes=30), 2.0) == 1.0
    assert service.estimate(12, 0.06) == pytest.approx(0.015)


def test_gpu_session_adds_then_removes_an_ai_connection(
    new_client: Callable[[str], TestClient],
    cloud_settings: Settings,
    fake_backend: service.Backend,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GPU-02 : session réservée, la connexion « Session GPU OVH » n'existe que pendant."""
    cloud_settings.cloud_monthly_cap_eur = 20.0
    admin, user = _admin_and_user(new_client)
    assert (
        user.post("/api/cloud/gpu", json={"model": "openai/gpt-oss-120b", "hours": 1}).status_code
        == 403
    )
    seen: list[str] = []
    started: dict[str, int] = {}

    async def probe(endpoint: str, key: str) -> bool:
        seen.append(endpoint)
        assert len(key) > 20
        with session_factory() as s:
            conns = s.query(AIConnection).filter_by(label=service.GPU_LABEL).all()
            assert conns == []  # pas de connexion tant que le modèle ne répond pas
        return len(seen) >= 2

    async def deferred(*_: Any, **__: Any) -> None:
        return None

    monkeypatch.setattr(service, "run_gpu", deferred)
    bad = admin.post("/api/cloud/gpu", json={"model": "pas un modèle", "hours": 1})
    assert bad.status_code == 409 and "organisation/nom" in bad.json()["detail"]
    long = admin.post("/api/cloud/gpu", json={"model": "openai/gpt-oss-120b", "hours": 9})
    assert long.status_code == 409 and "Durée" in long.json()["detail"]
    created = admin.post("/api/cloud/gpu", json={"model": "openai/gpt-oss-120b", "hours": 1})
    assert created.status_code == 202, created.text
    started["id"] = created.json()["id"]
    again = admin.post("/api/cloud/gpu", json={"model": "openai/gpt-oss-120b", "hours": 1})
    assert again.status_code == 409 and "déjà" in again.json()["detail"]

    async def go() -> None:
        task = asyncio.create_task(
            _REAL_RUN_GPU(started["id"], session_factory, fake_backend, cloud_settings, probe, 0.01)
        )
        for _ in range(500):
            await asyncio.sleep(0.01)
            with session_factory() as s:
                job = s.get(CloudJob, started["id"])
                assert job is not None
                if job.status == "running":
                    break
        with session_factory() as s:
            conn = s.query(AIConnection).filter_by(label=service.GPU_LABEL).one()
            assert conn.base_url == "https://203-0-113-1.sslip.io/v1"
            assert conn.model == "gpt-oss-120b" and conn.kind == "openai_compatible"
        stopped = admin.post(f"/api/cloud/jobs/{started['id']}/stop")
        assert stopped.status_code == 200, stopped.text
        await asyncio.wait_for(task, 5)

    asyncio.run(go())
    with session_factory() as s:
        job = s.get(CloudJob, started["id"])
        assert job is not None and job.status == "done" and job.cost_eur is not None
        assert s.query(AIConnection).filter_by(label=service.GPU_LABEL).count() == 0
    cloud = fake_backend.cloud
    assert isinstance(cloud, FakeCloud) and cloud.instances == {}
    assert admin.post(f"/api/cloud/jobs/{started['id']}/stop").status_code == 409


def test_gpu_user_data_serves_the_model_behind_https_with_a_key() -> None:
    from app.cloud.bootstrap import gpu_user_data

    data = gpu_user_data(
        model="openai/gpt-oss-120b",
        served_name="gpt-oss-120b",
        api_key="clé'x",
        hours=2,
        hf_token=None,
    )
    assert "--api-key 'clé'\"'\"'x'" in data
    assert "--host 127.0.0.1 --port 8000" in data  # vLLM jamais exposé sans HTTPS
    assert 'caddy reverse-proxy --from "$HOST"' in data
    assert "sleep 8100; poweroff -f" in data
    assert "HF_TOKEN" not in data


def test_ghost_jobs_without_instance_are_failed_after_their_delay(
    session_factory: sessionmaker[Session],
) -> None:
    """Tâche restée « en attente » (API redémarrée avant le lancement) : ne bloque pas à vie."""
    store = MemoryStore({})
    be = service.Backend(FakeCloud(store), store)
    now = datetime.now(UTC)
    with session_factory() as s:
        user = User(email="g@b.c", password_hash="x", is_admin=True)
        s.add(user)
        s.commit()
        ghost = CloudJob(
            user_id=user.id,
            script="x",
            minutes=1,
            packages=[],
            eur_per_hour=0.06,
            estimate_eur=0.004,
            status="pending",
            created_at=now - timedelta(hours=2),
        )
        recent = CloudJob(
            user_id=user.id,
            script="x",
            minutes=1,
            packages=[],
            eur_per_hour=0.06,
            estimate_eur=0.004,
            status="pending",
            created_at=now,
        )
        s.add_all([ghost, recent])
        s.commit()
        ids = (ghost.id, recent.id)
    asyncio.run(service.reap(session_factory, be, now))
    with session_factory() as s:
        g, r = s.get(CloudJob, ids[0]), s.get(CloudJob, ids[1])
        assert g is not None and g.status == "failed" and g.cost_eur == 0.0
        assert r is not None and r.status == "pending"


def test_odd_results_and_names_are_refused() -> None:
    with pytest.raises(ValueError):
        service._result(b"[]")
    clean = service._result(b'{"exit_code": "x", "stdout": 3, "files": [], "error": null}')
    assert clean["exit_code"] == -1 and clean["stdout"] == "3" and clean["files"] == {}
    with pytest.raises(ValueError, match="même nom"):
        service.pack({"a/x.txt": b"1", "b/x.txt": b"2"})


def test_user_data_hides_links_and_stops_on_missing_packages() -> None:
    data = user_data(
        script_url="https://s3/get",
        inputs_url=None,
        result_url="https://s3/put",
        minutes=1,
        packages=["numpy"],
    )
    assert "chmod 600 /var/log/cursus-job.log" in data
    assert "chmod -R go-rwx /var/lib/cloud" in data
    assert "|| { fail 'paquets non installés'; finish; }" in data
    assert "-d 169.254.169.254 -m owner ! --uid-owner 0 -j REJECT" in data
    assert data.index("pkill -9 -u runner") < data.rindex("finish")


def test_month_spent_counts_estimates_when_cost_is_unknown(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory() as s:
        user = User(email="m@b.c", password_hash="x", is_admin=True)
        s.add(user)
        s.commit()
        s.add_all(
            [
                CloudJob(
                    user_id=user.id,
                    script="x",
                    minutes=1,
                    packages=[],
                    eur_per_hour=1,
                    estimate_eur=0.5,
                    status="failed",
                    cost_eur=None,
                ),
                CloudJob(
                    user_id=user.id,
                    script="x",
                    minutes=1,
                    packages=[],
                    eur_per_hour=1,
                    estimate_eur=0.5,
                    status="done",
                    cost_eur=0.2,
                ),
            ]
        )
        s.commit()
        assert service.month_spent(s) == pytest.approx(0.7)


def _gpu_job(s: Session, settings: Settings, **extra: Any) -> CloudJob:
    from app.auth import crypto

    user = s.query(User).filter_by(email="gpu@b.c").one_or_none()
    if user is None:
        user = User(email="gpu@b.c", password_hash="x", is_admin=True)
        s.add(user)
        s.commit()
    job = CloudJob(
        user_id=user.id,
        purpose="gpu",
        script="",
        minutes=60,
        packages=[],
        eur_per_hour=2.8,
        estimate_eur=4.2,
        model="openai/gpt-oss-120b",
        secret=crypto.encrypt(settings.secret_key, "cle-de-test-assez-longue"),
        **extra,
    )
    s.add(job)
    s.commit()
    s.refresh(job)
    return job


def test_gpu_stop_during_startup_is_honoured(
    cloud_settings: Settings, session_factory: sessionmaker[Session]
) -> None:
    """Revuo : un arrêt demandé pendant le démarrage arrête tout, sans connexion ajoutée."""
    store = MemoryStore({})
    be = service.Backend(FakeCloud(store), store)
    with session_factory() as s:
        job_id = _gpu_job(s, cloud_settings).id

    async def never(endpoint: str, key: str) -> bool:
        with session_factory() as s:
            job = s.get(CloudJob, job_id)
            assert job is not None
            if job.status != "stopping":
                service.stop_gpu(s, job)
        return False

    asyncio.run(
        asyncio.wait_for(_REAL_RUN_GPU(job_id, session_factory, be, cloud_settings, never, 0.01), 5)
    )
    with session_factory() as s:
        job = s.get(CloudJob, job_id)
        assert job is not None and job.status == "done" and job.connection_id is None
        assert s.query(AIConnection).count() == 0
    assert isinstance(be.cloud, FakeCloud) and be.cloud.instances == {}


def test_gpu_stop_before_start_and_stop_is_conditional(
    cloud_settings: Settings, session_factory: sessionmaker[Session]
) -> None:
    store = MemoryStore({})
    be = service.Backend(FakeCloud(store), store)
    with session_factory() as s:
        first = _gpu_job(s, cloud_settings)
        service.stop_gpu(s, first)
        job_id = first.id
    asyncio.run(_REAL_RUN_GPU(job_id, session_factory, be, cloud_settings, service.fake_probe))
    with session_factory() as s:
        job = s.get(CloudJob, job_id)
        assert job is not None and job.status == "done" and job.cost_eur == 0.0
        with pytest.raises(CloudError):
            service.stop_gpu(s, job)
        assert job.status == "done"
    assert isinstance(be.cloud, FakeCloud) and be.cloud.deleted == []


def test_gpu_startup_tolerates_a_few_api_failures(
    cloud_settings: Settings, session_factory: sessionmaker[Session]
) -> None:
    store = MemoryStore({})
    cloud = FakeCloud(store)
    be = service.Backend(cloud, store)
    real_get = cloud.get
    failures = iter([True, True, False])

    async def flaky(instance_id: str) -> Any:
        if next(failures, False):
            raise CloudError("503 chez OVH")
        return await real_get(instance_id)

    cloud.get = flaky  # type: ignore[method-assign]
    with session_factory() as s:
        job_id = _gpu_job(s, cloud_settings).id

    async def go() -> None:
        task = asyncio.create_task(
            _REAL_RUN_GPU(job_id, session_factory, be, cloud_settings, service.fake_probe, 0.01)
        )
        for _ in range(300):
            await asyncio.sleep(0.01)
            with session_factory() as s:
                job = s.get(CloudJob, job_id)
                assert job is not None
                if job.status == "running":
                    service.stop_gpu(s, job)
                    break
        await asyncio.wait_for(task, 5)

    asyncio.run(go())
    with session_factory() as s:
        job = s.get(CloudJob, job_id)
        assert job is not None and job.status == "done" and job.error is None


def test_reaper_removes_leftover_gpu_connections_and_shutoff_gpu_instances(
    cloud_settings: Settings, session_factory: sessionmaker[Session]
) -> None:
    from app.cloud.ovh import Instance

    store = MemoryStore({})
    cloud = FakeCloud(store)
    be = service.Backend(cloud, store)
    now = datetime.now(UTC)
    with session_factory() as s:
        done = _gpu_job(s, cloud_settings, status="done")
        conn = AIConnection(user_id=done.user_id, kind="openai_compatible", label="x", model="m")
        s.add(conn)
        s.commit()
        done.connection_id = conn.id
        live = _gpu_job(s, cloud_settings, status="running", created_at=now)
        s.commit()
        done_id, live_id = done.id, live.id
    cloud.instances["i-off"] = Instance("i-off", f"cursus-gpu-{live_id}", "SHUTOFF", now, None)
    removed = asyncio.run(service.reap(session_factory, be, now))
    assert removed == 1 and cloud.instances == {}
    with session_factory() as s:
        done_job = s.get(CloudJob, done_id)
        assert done_job is not None and done_job.connection_id is None
        assert s.query(AIConnection).count() == 0
        live_job = s.get(CloudJob, live_id)
        assert live_job is not None and live_job.status == "failed"
