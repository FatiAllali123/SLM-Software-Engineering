"""Rang 4 : clé d'API, limite de débit, expiration des validations en attente."""
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from Backend.app import access, approval_store
from Backend.app.audit import read_recent
from Backend.app.config import Settings, get_settings
from Backend.app.main import app

client = TestClient(app)
CODE = {"code": "def f():\n    return 1\n"}
KEY = "cle-de-test-0123456789"


# ---------- clé d'API ----------
def test_without_api_key_configured_everything_stays_open():
    assert client.post("/analyze", json=CODE).status_code == 200


def test_missing_key_is_refused_with_a_fixed_message(monkeypatch):
    monkeypatch.setenv("API_KEY", KEY)
    response = client.post("/analyze", json=CODE)
    body = response.json()
    assert response.status_code == 401
    assert body["status"] == "blocked"
    assert body["error"]["code"] == "UNAUTHORIZED"
    assert body["error"]["message"] == "Clé d'API manquante ou invalide."


def test_wrong_key_is_refused_and_never_echoed(monkeypatch):
    monkeypatch.setenv("API_KEY", KEY)
    response = client.post("/analyze", json=CODE, headers={"X-API-Key": "mauvaise-cle-secrete"})
    assert response.status_code == 401
    assert "mauvaise-cle-secrete" not in response.text and KEY not in response.text


def test_right_key_is_accepted_on_every_task_route(monkeypatch):
    monkeypatch.setenv("API_KEY", KEY)
    headers = {"X-API-Key": KEY}
    assert client.post("/analyze", json=CODE, headers=headers).status_code == 200
    assert client.post("/review", json=CODE, headers=headers).status_code == 200
    assert client.post("/generate-tests", json=CODE, headers=headers).status_code == 200
    assert client.post("/execute", json={**CODE, "timeout_seconds": 5}, headers=headers).status_code in (200, 500)


def test_execute_and_approvals_are_protected_too(monkeypatch):
    monkeypatch.setenv("API_KEY", KEY)
    assert client.post("/execute", json=CODE).status_code == 401
    assert client.post("/approvals/aaaaaaaaaaaa", json={"approved": True}).status_code == 401


def test_health_stays_open_without_a_key(monkeypatch):
    monkeypatch.setenv("API_KEY", KEY)
    assert client.get("/health").status_code == 200


def test_the_key_is_checked_before_the_body(monkeypatch):
    monkeypatch.setenv("API_KEY", KEY)
    assert client.post("/analyze", json={"nimporte": "quoi"}).status_code == 401


def test_refused_calls_are_in_the_audit_journal_without_the_key(monkeypatch):
    monkeypatch.setenv("API_KEY", KEY)
    client.post("/analyze", json=CODE, headers={"X-API-Key": "mauvaise-cle-secrete"})
    client.post("/approvals/aaaaaaaaaaaa", json={"approved": True})
    rows = read_recent(10)
    reasons = [r["reason"] for r in rows if r["decision"] == "blocked"]
    assert reasons.count("UNAUTHORIZED") == 2
    assert "mauvaise-cle-secrete" not in str(rows) and KEY not in str(rows)


def test_settings_never_show_the_key():
    assert "API_KEY" not in repr(Settings(api_key=KEY)) and KEY not in repr(Settings(api_key=KEY))


def test_invalid_numeric_settings_fall_back_to_defaults(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "beaucoup")
    monkeypatch.setenv("APPROVAL_TTL_MINUTES", "-5")
    settings = get_settings()
    assert settings.rate_limit_per_minute == 60
    assert settings.approval_ttl_minutes == 0


# ---------- limite de débit ----------
def test_requests_over_the_limit_get_429(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "3")
    codes = [client.post("/analyze", json=CODE).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    last = client.post("/analyze", json=CODE)
    assert last.json()["error"]["code"] == "RATE_LIMITED"
    assert last.json()["status"] == "blocked"
    assert last.headers["Retry-After"] == "60"


def test_the_window_slides(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "2")
    clock = {"t": 1000.0}
    monkeypatch.setattr(access, "_now", lambda: clock["t"])
    assert [client.post("/analyze", json=CODE).status_code for _ in range(3)] == [200, 200, 429]
    clock["t"] += 61
    assert client.post("/analyze", json=CODE).status_code == 200


def test_health_is_not_limited(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "1")
    assert all(client.get("/health").status_code == 200 for _ in range(5))


def test_wrong_keys_count_against_the_limit(monkeypatch):
    monkeypatch.setenv("API_KEY", KEY)
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "3")
    codes = [client.post("/analyze", json=CODE, headers={"X-API-Key": f"essai-{i}"}).status_code for i in range(5)]
    assert codes == [401, 401, 401, 429, 429]


def test_rate_limited_calls_are_journaled(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "1")
    client.post("/analyze", json=CODE)
    client.post("/analyze", json=CODE)
    assert any(r["reason"] == "RATE_LIMITED" and r["decision"] == "blocked" for r in read_recent(10))


def test_zero_disables_the_limit(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "0")
    assert all(client.post("/analyze", json=CODE).status_code == 200 for _ in range(10))


# ---------- expiration des validations ----------
def _pending(request_id="abcdef012345", age_minutes=0):
    approval_store.create_pending(request_id, "generate_tests", ["injection_signal"], "print('ok')\n")
    if age_minutes:
        old = (approval_store.datetime.now(approval_store.timezone.utc)
               - approval_store.timedelta(minutes=age_minutes)).isoformat(timespec="milliseconds")
        path = get_settings().audit_db_path
        with closing(sqlite3.connect(path)) as conn:
            with conn:
                conn.execute("UPDATE approvals SET created_at = ? WHERE request_id = ?", (old, request_id))
    return request_id


def test_a_fresh_pending_approval_can_be_decided():
    rid = _pending()
    response = client.post(f"/approvals/{rid}", json={"approved": False})
    assert response.status_code == 200
    assert response.json()["result"]["state"] == "rejected"


def test_an_old_pending_approval_expires_and_cannot_be_decided():
    rid = _pending(age_minutes=16)
    response = client.post(f"/approvals/{rid}", json={"approved": True})
    body = response.json()
    assert response.status_code == 410
    assert body["error"]["code"] == "APPROVAL_EXPIRED"
    assert body["error"]["message"] == "Cette validation a expiré : relancez la demande."
    assert approval_store.get(rid)["status"] == "pending"   # rien n'a été exécuté
    assert any(r["reason"] == "APPROVAL_EXPIRED" for r in read_recent(10))


def test_the_ttl_is_configurable(monkeypatch):
    rid = _pending(age_minutes=16)
    monkeypatch.setenv("APPROVAL_TTL_MINUTES", "30")
    assert client.post(f"/approvals/{rid}", json={"approved": False}).status_code == 200


def test_ttl_zero_means_no_expiry(monkeypatch):
    rid = _pending(age_minutes=5000)
    monkeypatch.setenv("APPROVAL_TTL_MINUTES", "0")
    assert client.post(f"/approvals/{rid}", json={"approved": False}).status_code == 200


def test_an_already_decided_old_approval_stays_409_not_410():
    rid = _pending()
    client.post(f"/approvals/{rid}", json={"approved": False})
    with closing(sqlite3.connect(get_settings().audit_db_path)) as conn:
        with conn:
            conn.execute("UPDATE approvals SET created_at = '2020-01-01T00:00:00.000+00:00' WHERE request_id = ?", (rid,))
    assert client.post(f"/approvals/{rid}", json={"approved": True}).status_code == 409


def test_the_expired_approval_never_runs_the_sandbox(monkeypatch):
    rid = _pending(age_minutes=60)
    calls = []
    monkeypatch.setattr("Backend.app.routes.approvals.run_code", lambda *a, **k: calls.append(1))
    client.post(f"/approvals/{rid}", json={"approved": True})
    assert calls == []


# ---------- corps JSON illisible : le contrôle d'accès passe quand même en premier ----------
BAD_JSON = {"content": "{pas du json", "headers": {"Content-Type": "application/json"}}


def test_unreadable_json_without_key_gets_401_not_400(monkeypatch):
    monkeypatch.setenv("API_KEY", KEY)
    response = client.post("/analyze", **BAD_JSON)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_unreadable_json_with_the_right_key_is_a_plain_400(monkeypatch):
    monkeypatch.setenv("API_KEY", KEY)
    response = client.post("/analyze", content=BAD_JSON["content"],
                           headers={**BAD_JSON["headers"], "X-API-Key": KEY})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_unreadable_json_counts_against_the_rate_limit(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "2")
    codes = [client.post("/analyze", **BAD_JSON).status_code for _ in range(4)]
    assert codes == [400, 400, 429, 429]


def test_a_valid_request_with_wrong_fields_is_counted_only_once(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "2")
    codes = [client.post("/analyze", json={"nimporte": "quoi"}).status_code for _ in range(3)]
    assert codes == [400, 400, 429]


def test_unreadable_json_on_approvals_also_needs_the_key(monkeypatch):
    monkeypatch.setenv("API_KEY", KEY)
    assert client.post("/approvals/aaaaaaaaaaaa", **BAD_JSON).status_code == 401
