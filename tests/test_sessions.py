"""Tests for independent simulated CloudPilot sessions and timeout settings."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.sessions import service

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated_sessions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'sessions.db'}")
    monkeypatch.setattr(service, "DEFAULT_TIMEOUT", 15)
    monkeypatch.setattr(service, "WARNING_MINUTES", 2)


def test_provider_sessions_are_independent() -> None:
    client.post("/api/v1/sessions/end-all")
    aws = client.post("/api/v1/sessions/aws/start")
    azure = client.post("/api/v1/sessions/azure/start")
    assert aws.status_code == 200
    assert azure.status_code == 200

    ended = client.post("/api/v1/sessions/aws/end")
    assert ended.status_code == 200
    snapshot = client.get("/api/v1/sessions").json()
    by_provider = {item["provider"]: item for item in snapshot["providers"]}
    assert by_provider["aws"]["session"] is None
    assert by_provider["azure"]["session"]["status"] == "active"


def test_end_all_sessions() -> None:
    client.post("/api/v1/sessions/end-all")
    client.post("/api/v1/sessions/gcp/start")
    response = client.post("/api/v1/sessions/end-all")
    assert response.status_code == 200
    assert response.json()["ended_count"] >= 1
    assert client.get("/api/v1/sessions").json()["active_sessions"] == 0


def test_invalid_provider_is_rejected() -> None:
    response = client.post("/api/v1/sessions/oracle/start")
    assert response.status_code == 404


def test_timeout_can_be_configured_and_persisted() -> None:
    response = client.post(
        "/api/v1/sessions/settings", json={"idle_timeout_minutes": 10}
    )
    assert response.status_code == 200
    assert response.json()["idle_timeout_minutes"] == 10
    assert client.get("/api/v1/sessions").json()["idle_timeout_minutes"] == 10
    client.post("/api/v1/sessions/settings", json={"idle_timeout_minutes": 15})


def test_timeout_rejects_unsupported_value() -> None:
    response = client.post(
        "/api/v1/sessions/settings", json={"idle_timeout_minutes": 7}
    )
    assert response.status_code == 422


def test_polling_does_not_extend_sessions(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    monkeypatch.setattr(service, "_now", lambda: now)
    started = client.post("/api/v1/sessions/aws/start").json()
    assert started["seconds_until_expiry"] == 900
    now += timedelta(minutes=13)
    snapshot = client.get("/api/v1/sessions").json()
    assert snapshot["history"][0]["warning"]
    assert snapshot["history"][0]["seconds_until_expiry"] == 120
    again = client.post("/api/v1/sessions/aws/start").json()
    assert again["id"] == started["id"]
    assert again["last_activity_at"] == started["started_at"]
    refreshed = client.post("/api/v1/sessions/aws/activity").json()
    assert not refreshed["warning"]
    assert refreshed["seconds_until_expiry"] == 900
    now += timedelta(minutes=15)
    assert client.post("/api/v1/sessions/aws/activity").status_code == 409
    assert client.post("/api/v1/sessions/aws/end").status_code == 409
    snapshot = client.get("/api/v1/sessions").json()
    assert snapshot["active_sessions"] == 0
    assert snapshot["history"][0]["end_reason"] == "idle_timeout"
    assert snapshot["history"][0]["ended_at"] == refreshed["expires_at"]


def test_timeout_change_cannot_revive_expired_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    monkeypatch.setattr(service, "_now", lambda: now)
    started = service.start_session("aws")
    now += timedelta(minutes=16)
    service.set_idle_timeout(30)
    session = service.list_sessions()["history"][0]
    assert session["status"] == "ended"
    assert session["ended_at"] == started["expires_at"]


def test_shorter_timeout_applies_to_each_last_activity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    monkeypatch.setattr(service, "_now", lambda: now)
    service.start_session("aws")
    service.start_session("gcp")
    now += timedelta(minutes=4)
    service.record_activity("gcp")
    now += timedelta(minutes=2)
    service.set_idle_timeout(5)
    snapshot = service.list_sessions()
    assert snapshot["active_sessions"] == 1
    sessions = {s["provider"]: s for s in snapshot["history"]}
    assert sessions["aws"]["end_reason"] == "idle_timeout"
    assert sessions["gcp"]["seconds_until_expiry"] == 180


def test_recent_history_limit_does_not_hide_older_active_sessions() -> None:
    started = service.start_session("aws")
    for _ in range(26):
        service.start_session("azure")
        service.end_session("azure")
    snapshot = service.list_sessions()
    assert len(snapshot["history"]) == 25
    assert all(s["provider"] == "azure" for s in snapshot["history"])
    assert snapshot["active_sessions"] == 1
    active = [p["session"] for p in snapshot["providers"] if p["session"]]
    assert active[0]["id"] == started["id"]


def test_concurrent_starts_reuse_one_session() -> None:
    with ThreadPoolExecutor(max_workers=4) as pool:
        sessions = list(pool.map(service.start_session, ["aws"] * 8))
    assert len({s["id"] for s in sessions}) == 1
    assert len(service.list_sessions()["history"]) == 1
