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


def test_reaper_deletes_shutoff_gpu_instances_and_expires_old_proposals(
    cloud_settings: Settings, session_factory: sessionmaker[Session]
) -> None:
    from app.cloud.ovh import Instance

    store = MemoryStore({})
    cloud = FakeCloud(store)
    be = service.Backend(cloud, store)
    now = datetime.now(UTC)
    with session_factory() as s:
        live = _gpu_job(s, cloud_settings, status="running", created_at=now)
        old = _gpu_job(s, cloud_settings, status="proposed", created_at=now - timedelta(hours=2))
        fresh = _gpu_job(s, cloud_settings, status="proposed", created_at=now)
        live_id, old_id, fresh_id = live.id, old.id, fresh.id
    cloud.instances["i-off"] = Instance("i-off", f"cursus-gpu-{live_id}", "SHUTOFF", now, None)
    removed = asyncio.run(service.reap(session_factory, be, now))
    assert removed == 1 and cloud.instances == {}
    with session_factory() as s:
        live_job = s.get(CloudJob, live_id)
        assert live_job is not None and live_job.status == "failed"
        assert "éteinte" in (live_job.error or "")
        expired = s.get(CloudJob, old_id)
        assert expired is not None and expired.status == "expired" and expired.cost_eur == 0.0
        waiting = s.get(CloudJob, fresh_id)
        assert waiting is not None and waiting.status == "proposed"


# --- GPU-03 / INS-06 : fournisseur « ovh_gpu », GPU autorisés, demandes de l'IA ------------


def test_catalog_picks_the_cheapest_allowed_gpu_that_fits() -> None:
    from app.ai.registry import GPU_MODELS
    from app.cloud import catalog

    assert GPU_MODELS == tuple(m.repo for m in catalog.MODELS)
    small = catalog.known_model("openai/gpt-oss-20b")
    big = catalog.known_model("openai/gpt-oss-120b")
    assert small is not None and big is not None
    allowed = list(catalog.DEFAULT_ALLOWED)
    assert service.gpu_plan(small.repo, small.weights_gb, "auto", allowed).flavor == (
        catalog.flavor("l4-90")
    )
    plan = service.gpu_plan(big.repo, big.weights_gb, "auto", allowed)
    assert plan.flavor is not None and plan.flavor.name == "h100-380" and plan.error is None
    assert plan.start_minutes == catalog.startup_minutes(big.weights_gb)
    assert plan.start_eur == round(plan.start_minutes / 60 * 2.80, 2)
    # Trop petit, non autorisé, taille inconnue, aucun GPU assez grand.
    assert "trop peu" in (service.gpu_plan(big.repo, big.weights_gb, "l4-90", allowed).error or "")
    assert "autorisé" in (
        service.gpu_plan(big.repo, big.weights_gb, "h200-1920", allowed).error or ""
    )
    assert "inconnue" in (service.gpu_plan("a/b", None, "auto", allowed).error or "")
    deepseek = catalog.known_model("deepseek-ai/DeepSeek-V3.1")
    assert deepseek is not None
    assert "Aucun GPU" in (
        service.gpu_plan(deepseek.repo, deepseek.weights_gb, "auto", allowed).error or ""
    )
    assert service.gpu_plan(
        deepseek.repo, deepseek.weights_gb, "auto", [*allowed, "h200-1920"]
    ).flavor == catalog.flavor("h200-1920")


def test_hugging_face_size_counts_only_safetensors() -> None:
    from app.cloud import catalog

    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/api/models/org/modele"
        siblings = [
            {"rfilename": "model-1.safetensors", "size": 4_000_000_000},
            {"rfilename": "model-2.safetensors", "size": 3_500_000_000},
            {"rfilename": "pytorch_model.bin", "size": 9_000_000_000},
        ]
        return httpx2.Response(200, json={"siblings": siblings})

    transport = httpx2.MockTransport(handler)
    assert asyncio.run(catalog.hf_weights_gb("org/modele", transport)) == 7.5
    assert asyncio.run(catalog.hf_weights_gb("pas un dépôt", transport)) is None


def test_ovh_resolves_the_gpu_flavor_by_name() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path.endswith("/auth/time"):
            return httpx2.Response(200, json=1700000000)
        if path.endswith("/flavor"):
            assert request.url.params["region"] == "GRA11"
            return httpx2.Response(
                200, json=[{"id": "f-l4", "name": "l4-90"}, {"id": "f-h100", "name": "h100-380"}]
            )
        if request.method == "POST":
            seen.append(json.loads(request.content))
            return httpx2.Response(200, json={"id": "op"})
        return httpx2.Response(200, json={"status": "completed", "resourceId": "i-1"})

    cloud = OvhCloud(
        "https://api.test/1.0", "ak", "as", "ck", "p", "GRA11", "f-b3", "img",
        transport=httpx2.MockTransport(handler), poll_seconds=0, gpu_image_id="img-gpu",
    )  # fmt: skip
    assert asyncio.run(cloud.create("cursus-gpu-1", "#!", gpu_flavor="h100-380")) == "i-1"
    assert seen[0]["flavor"] == {"id": "f-h100"} and seen[0]["bootFrom"] == {"imageId": "img-gpu"}
    with pytest.raises(CloudError, match="indisponible"):
        asyncio.run(cloud.create("cursus-gpu-2", "#!", gpu_flavor="h200-1920"))


def _gpu_connection(admin: TestClient, **options: Any) -> int:
    out = admin.post(
        "/api/settings/connections",
        json={
            "kind": "ovh_gpu",
            "model": "openai/gpt-oss-120b",
            "options": {"flavor": "auto", "hours": 1, **options},
        },
    )
    assert out.status_code == 201, out.text
    conn = next(c for c in out.json()["connections"] if c["kind"] == "ovh_gpu")
    assert conn["complete"] and conn["options"] == {"flavor": "auto", "hours": 1, **options}
    return int(conn["id"])


def test_gpu_provider_is_admin_only_and_shows_plan_and_preferences(
    new_client: Callable[[str], TestClient], cloud_settings: Settings
) -> None:
    admin, user = _admin_and_user(new_client)
    refused = user.post(
        "/api/settings/connections", json={"kind": "ovh_gpu", "model": "openai/gpt-oss-120b"}
    )
    assert refused.status_code == 404
    bad = admin.post(
        "/api/settings/connections",
        json={"kind": "ovh_gpu", "model": "openai/gpt-oss-120b", "options": {"flavor": "x"}},
    )
    assert bad.status_code == 422
    _gpu_connection(admin)
    overview = admin.get("/api/cloud").json()
    allowed = {f["name"] for f in overview["gpu_flavors"] if f["allowed"]}
    assert allowed == {"l4-90", "l40s-90", "h100-380"} and overview["auto_approve"] is False
    plan = admin.get("/api/cloud/gpu/plan", params={"model": "openai/gpt-oss-120b"}).json()
    assert plan["flavor"] == "h100-380" and plan["eur_per_hour"] == 2.80
    assert plan["start_minutes"] > 12 and plan["error"] is None
    assert user.get("/api/cloud/gpu/plan", params={"model": "a/b"}).status_code == 403
    saved = admin.put(
        "/api/cloud/preferences",
        json={"gpu_flavors": ["h100-1520", "l4-90"], "auto_approve": True, "auto_max_eur": 2.5},
    )
    assert saved.status_code == 200, saved.text
    data = saved.json()
    assert {f["name"] for f in data["gpu_flavors"] if f["allowed"]} == {"l4-90", "h100-1520"}
    assert data["auto_approve"] is True and data["auto_max_eur"] == 2.5
    plan = admin.get("/api/cloud/gpu/plan", params={"model": "openai/gpt-oss-120b"}).json()
    assert plan["flavor"] == "h100-1520"
    assert (
        admin.put(
            "/api/cloud/preferences",
            json={"gpu_flavors": ["x"], "auto_approve": False, "auto_max_eur": 1},
        ).status_code
        == 422
    )


def test_gpu_session_from_the_provider_serves_the_connection(
    new_client: Callable[[str], TestClient],
    cloud_settings: Settings,
    fake_backend: service.Backend,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GPU-03 : lancée depuis le fournisseur, la session sert la connexion « ovh_gpu »."""
    cloud_settings.cloud_monthly_cap_eur = 20.0
    admin, _ = _admin_and_user(new_client)
    conn_id = _gpu_connection(admin)
    settings_out = admin.get("/api/settings").json()
    assert next(c for c in settings_out["connections"] if c["id"] == conn_id)["base_url"] is None

    async def deferred(*_: Any, **__: Any) -> None:
        return None

    monkeypatch.setattr(service, "run_gpu", deferred)
    started = admin.post("/api/cloud/gpu", json={"connection_id": conn_id, "hours": 1})
    assert started.status_code == 202, started.text
    job = started.json()
    assert job["status"] == "pending" and job["flavor"] == "h100-380" and job["origin"] == "admin"
    assert job["estimate_eur"] > 2.80  # une heure + le démarrage
    again = admin.post("/api/cloud/gpu", json={"connection_id": conn_id, "hours": 1})
    assert again.status_code == 409

    async def go() -> None:
        task = asyncio.create_task(
            _REAL_RUN_GPU(
                job["id"], session_factory, fake_backend, cloud_settings, service.fake_probe, 0.01
            )
        )
        for _ in range(300):
            await asyncio.sleep(0.01)
            with session_factory() as s:
                current = s.get(CloudJob, job["id"])
                assert current is not None
                if current.status == "running":
                    break
        listed = admin.get("/api/settings").json()
        conn = next(c for c in listed["connections"] if c["id"] == conn_id)
        assert conn["base_url"] == "https://203-0-113-1.sslip.io/v1"
        assert conn["model"] == "openai/gpt-oss-120b" and conn["secret_hint"] is None
        assert listed["active"]["main"].endswith("gpt-oss-120b")
        assert admin.post(f"/api/cloud/jobs/{job['id']}/stop").status_code == 200
        await asyncio.wait_for(task, 5)

    asyncio.run(go())
    cloud = fake_backend.cloud
    assert isinstance(cloud, FakeCloud) and cloud.flavors == ["h100-380"]
    assert cloud.instances == {}
    with session_factory() as s:
        done = s.get(CloudJob, job["id"])
        assert done is not None and done.status == "done" and done.endpoint is None
        assert s.get(AIConnection, conn_id) is not None  # le fournisseur reste


def _admin_settings(session_factory: sessionmaker[Session], **prefs: Any) -> int:
    with session_factory() as s:
        admin = User(email="ia@b.c", password_hash="x", is_admin=True)
        s.add(admin)
        s.commit()
        stored = service.preferences(s, admin)
        for name, value in prefs.items():
            setattr(stored, name, value)
        s.commit()
        return admin.id


def test_ai_never_starts_a_gpu_session_but_waits_for_one_being_started(
    cloud_settings: Settings,
    fake_backend: service.Backend,
    session_factory: sessionmaker[Session],
) -> None:
    """La session GPU se lance seulement par l'utilisateur : arrêtée, l'appel échoue sans rien
    demander ; lancée à l'instant, l'appel attend qu'elle réponde."""
    from app.ai.base import AIError
    from app.cloud.ondemand import GpuOnDemandProvider

    cloud_settings.cloud_monthly_cap_eur = 20.0
    user_id = _admin_settings(session_factory)
    with session_factory() as s:
        conn = AIConnection(
            user_id=user_id,
            kind="ovh_gpu",
            model="openai/gpt-oss-20b",
            options={"flavor": "auto", "hours": 1},
        )
        s.add(conn)
        s.commit()
        conn_id = conn.id
    provider = GpuOnDemandProvider(session_factory, user_id, conn_id, cloud_settings, 0.01)
    with pytest.raises(AIError, match="Session GPU arrêtée"):
        asyncio.run(provider.ensure())
    with session_factory() as s:
        assert s.query(CloudJob).count() == 0  # rien n'a été demandé

    async def started() -> tuple[str, str, str]:
        with session_factory() as s:
            user = s.get(User, user_id)
            conn = s.get(AIConnection, conn_id)
            assert user is not None and conn is not None
            plan = service.gpu_plan(conn.model, 13.8, "auto", ["l4-90"])
            job = service.request_gpu(s, user, cloud_settings, conn, plan, hours=1)
            assert job.status == "pending"
            service.spawn_gpu(job.id, session_factory, cloud_settings)
        result = await asyncio.wait_for(provider.ensure(), 5)
        for task in list(service._tasks):
            task.cancel()
        await asyncio.sleep(0.05)
        return result

    endpoint, key, model = asyncio.run(started())
    assert endpoint.endswith(".sslip.io/v1") and len(key) > 20 and model == "gpt-oss-20b"


def test_ai_can_ask_for_a_gpu_instance_for_parallel_computing(
    cloud_settings: Settings,
    fake_backend: service.Backend,
    session_factory: sessionmaker[Session],
) -> None:
    """INS-07 : script sur instance GPU (rare), parmi les GPU autorisés, toujours à valider."""
    cloud_settings.cloud_monthly_cap_eur = 20.0
    user_id = _admin_settings(session_factory, cloud_auto_approve=True, cloud_auto_max_eur=0.5)
    with session_factory() as s:
        user = s.get(User, user_id)
        assert user is not None
        with pytest.raises(CloudError, match="autorisé"):
            asyncio.run(
                service.propose_script(
                    s,
                    user,
                    cloud_settings,
                    script="x",
                    minutes=5,
                    packages=[],
                    reason="r",
                    gpu_flavor="h200-1920",
                )  # fmt: skip
            )
        with pytest.raises(CloudError, match="torch"):  # paquet GPU sur instance CPU
            asyncio.run(
                service.propose_script(
                    s, user, cloud_settings, script="x", minutes=5, packages=["torch"], reason="r"
                )
            )
        job = asyncio.run(
            service.propose_script(
                s,
                user,
                cloud_settings,
                script="import cupy",
                minutes=10,
                packages=["cupy", "numpy"],
                reason="Simulation de 10⁶ particules",
                gpu_flavor="h100-380",
            )  # fmt: skip
        )
        assert job.flavor == "h100-380" and job.eur_per_hour == 2.80
        assert job.estimate_eur == pytest.approx((10 + 15) / 60 * 2.80, abs=1e-3)
        assert job.status == "proposed"  # au-dessus du montant validé d'office
        service.approve(s, cloud_settings, job)
        job_id = job.id
    asyncio.run(service.run_job(job_id, session_factory, fake_backend, poll_seconds=0))
    cloud = fake_backend.cloud
    assert isinstance(cloud, FakeCloud) and cloud.flavors[-1] == "h100-380"
    with session_factory() as s:
        done = s.get(CloudJob, job_id)
        assert done is not None and done.status == "done"


def test_gpu_script_user_data_installs_gpu_packages_before_cutting_the_network() -> None:
    data = user_data(
        script_url="https://s3/s",
        inputs_url=None,
        result_url="https://s3/r",
        minutes=5,
        packages=["numpy", "cupy"],
        gpu=True,
    )
    assert "nvidia-smi" in data and "cupy-cuda12x" in data and "python3-numpy" in data
    assert data.index("pip3 install") < data.index("iptables -A OUTPUT -m owner --uid-owner")
    assert "sleep 1800" in data  # 5 min + 10 min + 15 min d'installation
    cpu = user_data(
        script_url="https://s3/s",
        inputs_url=None,
        result_url="https://s3/r",
        minutes=5,
        packages=["cupy"],
    )
    assert "pip3" not in cpu and "nvidia-smi" not in cpu


def test_auto_approval_launches_without_asking_under_the_limit(
    cloud_settings: Settings,
    fake_backend: service.Backend,
    session_factory: sessionmaker[Session],
) -> None:
    cloud_settings.cloud_monthly_cap_eur = 20.0
    user_id = _admin_settings(session_factory, cloud_auto_approve=True, cloud_auto_max_eur=0.01)
    with session_factory() as s:
        user = s.get(User, user_id)
        assert user is not None
        cheap = asyncio.run(
            service.propose_script(
                s, user, cloud_settings, script="print(1)", minutes=1, packages=[], reason="essai"
            )
        )
        assert cheap.status == "pending" and cheap.origin == "ia"
        cheap.status = "done"
        s.commit()
        dear = asyncio.run(
            service.propose_script(
                s, user, cloud_settings, script="print(2)", minutes=15, packages=[], reason="long"
            )
        )
        assert dear.status == "proposed"  # au-dessus du montant validé d'office


def test_script_proposals_are_listed_then_approved_or_rejected(
    new_client: Callable[[str], TestClient],
    cloud_settings: Settings,
    fake_backend: service.Backend,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin, user = _admin_and_user(new_client)
    with session_factory() as s:
        owner = s.query(User).filter_by(email="admin@example.com").one()
        first = asyncio.run(
            service.propose_script(
                s,
                owner,
                cloud_settings,
                script="print(open('/work/in/data.txt').read())",
                minutes=1,
                packages=[],
                reason="Vérifier le calcul de l'exercice",
                files={"data.txt": b"42"},
            )
        )
        second = asyncio.run(
            service.propose_script(
                s, owner, cloud_settings, script="print(3)", minutes=1, packages=[], reason="x"
            )
        )
        first_id, second_id = first.id, second.id
    assert user.get("/api/cloud/proposals").status_code == 403
    waiting = admin.get("/api/cloud/proposals").json()
    assert [j["id"] for j in waiting] == [first_id, second_id]
    assert waiting[0]["reason"] == "Vérifier le calcul de l'exercice"
    assert admin.post(f"/api/cloud/jobs/{second_id}/reject").json()["status"] == "rejected"
    assert admin.post(f"/api/cloud/jobs/{second_id}/approve").status_code == 409
    assert user.post(f"/api/cloud/jobs/{first_id}/approve").status_code == 403
    calls: list[tuple[Any, ...]] = []

    async def record(*args: Any, **__: Any) -> None:
        calls.append(args)

    monkeypatch.setattr(service, "run_job", record)
    approved = admin.post(f"/api/cloud/jobs/{first_id}/approve")
    assert approved.status_code == 200 and approved.json()["status"] == "pending"
    assert calls and calls[0][0] == first_id
    assert admin.get("/api/cloud/proposals").json() == []
    # Les fichiers gardés avec la demande sont bien transmis à l'instance.
    store = fake_backend.store
    assert isinstance(store, MemoryStore)
    assert asyncio.run(store.get(f"jobs/{first_id}/inputs.tar.gz")) is not None


def test_a_stopped_gpu_provider_stays_usable_as_a_role(
    new_client: Callable[[str], TestClient], cloud_settings: Settings
) -> None:
    """La connexion arrêtée n'est pas « en erreur » : l'IA lancera la session au besoin."""
    from app.ai import routes as ai_routes
    from app.ai.base import AIError
    from app.ai.registry import Connection, build_provider
    from app.cloud.ondemand import GpuOnDemandProvider

    admin, _ = _admin_and_user(new_client)
    conn_id = _gpu_connection(admin)
    data = admin.get("/api/settings").json()
    assert data["errors"] == {} and "main" in data["active"]
    choice = ai_routes._Choice(conn_id, "openai/gpt-oss-120b")
    with pytest.raises(AIError, match="Session GPU arrêtée"):
        build_provider(Connection("ovh_gpu", "openai/gpt-oss-120b", None, None), True)
    connections = {conn_id: Connection("ovh_gpu", "openai/gpt-oss-120b", None, None)}
    owner = User(id=1, email="x", password_hash="x", is_admin=True)
    built = ai_routes._build(choice, connections, {}, owner)
    assert isinstance(getattr(built, "inner", None), GpuOnDemandProvider)


def test_gpu_request_checks_model_and_hours(
    new_client: Callable[[str], TestClient],
    cloud_settings: Settings,
    fake_backend: service.Backend,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cloud_settings.cloud_monthly_cap_eur = 50.0
    admin, _ = _admin_and_user(new_client)
    conn_id = _gpu_connection(admin, hours=2)
    too_long = admin.post("/api/cloud/gpu", json={"connection_id": conn_id, "hours": 9})
    assert too_long.status_code == 409 and "Durée" in too_long.json()["detail"]
    with session_factory() as s:
        conn = s.get(AIConnection, conn_id)
        owner = s.query(User).filter_by(email="admin@example.com").one()
        assert conn is not None
        other = service.gpu_plan("openai/gpt-oss-20b", 13.8, "auto", ["l4-90"])
        with pytest.raises(CloudError, match="autre modèle"):
            service.request_gpu(s, owner, cloud_settings, conn, other, hours=1)

    async def deferred(*_: Any, **__: Any) -> None:
        return None

    monkeypatch.setattr(service, "run_gpu", deferred)
    started = admin.post("/api/cloud/gpu", json={"connection_id": conn_id})
    assert started.status_code == 202 and started.json()["minutes"] == 120  # durée enregistrée


def test_assistant_default_on_a_stopped_gpu_session_falls_back_to_the_main_ai(
    cloud_settings: Settings, session_factory: sessionmaker[Session]
) -> None:
    """IA par défaut d'un assistant sur une session GPU arrêtée : l'IA principale répond ;
    choisie dans la discussion, elle attend la session (GPU-03)."""
    from app.ai import routes as ai_routes
    from app.ai.options import RoleIn
    from app.cloud.ondemand import GpuOnDemandProvider
    from app.models import AIRole
    from tests.conftest import FakeProvider

    user_id = _admin_settings(session_factory)
    with session_factory() as s:
        conn = AIConnection(
            user_id=user_id,
            kind="ovh_gpu",
            model="openai/gpt-oss-20b",
            options={"flavor": "auto", "hours": 1},
        )
        s.add(conn)
        s.commit()
        s.add(AIRole(user_id=user_id, role="assistant", connection_id=conn.id, model=None))
        s.commit()
        user = s.get(User, user_id)
        assert user is not None
        main = FakeProvider()
        chosen = ai_routes.use_provider(main, ("assistant",), None, s, cloud_settings, user)
        assert chosen is main
        override = RoleIn(connection_id=conn.id, model=None)
        picked = ai_routes.use_provider(main, ("assistant",), override, s, cloud_settings, user)
        assert isinstance(getattr(picked, "inner", None), GpuOnDemandProvider)
        s.add(
            CloudJob(
                user_id=user_id,
                purpose="gpu",
                status="creating",
                connection_id=conn.id,
                script="",
                minutes=60,
                eur_per_hour=0.75,
                estimate_eur=1.0,
            )
        )
        s.commit()
        started = ai_routes.use_provider(main, ("assistant",), None, s, cloud_settings, user)
        assert isinstance(getattr(started, "inner", None), GpuOnDemandProvider)
