import pytest
from fastapi.testclient import TestClient

from app import main


def test_health_reports_ok_and_database_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "database_is_up", lambda: True)
    client = TestClient(main.app)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": True}


def test_health_reports_database_down(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "database_is_up", lambda: False)
    client = TestClient(main.app)

    assert client.get("/api/health").json()["database"] is False
