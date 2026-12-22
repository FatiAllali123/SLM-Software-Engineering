"""Validation humaine : réponse 202, POST /approvals/{id}, journal d'audit."""
import pytest
from fastapi.testclient import TestClient

from Backend.app.audit import read_recent
from Backend.app.main import app
from Backend.app.schemas import ExecuteResult

client = TestClient(app)

TESTS_RESULT = {"tests": "def test_a():\n    assert 1 == 1\n", "test_count": 1, "summary": "x"}
DEVOPS_RESULT = {"kind": "dockerfile", "verdict": "blocking", "findings": [], "summary": "x"}
CODE = "def f():\n    return 1\n"


class FakeSandbox:
    def __init__(self):
        self.programs = []

    def __call__(self, code, timeout_s):
        self.programs.append(code)
        return ExecuteResult(stdout="PASS test_a\n", stderr="", exit_code=0, timed_out=False, duration_ms=3)


@pytest.fixture(autouse=True)
def _isolated_db(tmp_path, monkeypatch):
    monkeypatch.setenv("AUDIT_DB_PATH", str(tmp_path / "audit.db"))


@pytest.fixture
def sandbox(monkeypatch):
    fake = FakeSandbox()
    monkeypatch.setattr("Backend.app.routes.approvals.run_code", fake)
    return fake


def _use_runner(monkeypatch, result, needs=True, reasons=None):
    def runner(**kwargs):
        return {"result": result, "metrics": {}, "trace": [],
                "needs_approval": needs, "approval_reasons": reasons or []}
    monkeypatch.setattr("Backend.app.adapters.pipeline._load_runner", lambda: runner)


def test_needs_approval_gives_202_and_runs_nothing(monkeypatch, sandbox):
    _use_runner(monkeypatch, TESTS_RESULT, reasons=["injection_signal"])
    response = client.post("/generate-tests", json={"code": CODE})
    body = response.json()
    assert response.status_code == 202
    assert body["status"] == "needs_approval"
    assert body["task"] == "generate_tests"
    assert body["approval"]["state"] == "pending"
    assert body["approval"]["reasons"] == ["injection_signal"]
    assert body["approval"]["decision_url"] == f"/approvals/{body['request_id']}"
    assert sandbox.programs == []


def test_without_the_flag_the_answer_is_a_normal_200(monkeypatch, sandbox):
    _use_runner(monkeypatch, TESTS_RESULT, needs=False)
    response = client.post("/generate-tests", json={"code": CODE})
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_approving_runs_the_generated_tests_in_the_sandbox(monkeypatch, sandbox):
    _use_runner(monkeypatch, TESTS_RESULT, reasons=["suspicious_output"])
    rid = client.post("/generate-tests", json={"code": CODE}).json()["request_id"]
    response = client.post(f"/approvals/{rid}", json={"approved": True})
    body = response.json()
    assert response.status_code == 200
    assert body["task"] == "execute"
    assert body["result"]["state"] == "executed"
    assert body["result"]["execution"]["exit_code"] == 0
    assert len(sandbox.programs) == 1
    assert "def test_a" in sandbox.programs[0] and "def f()" in sandbox.programs[0]


def test_rejecting_runs_nothing(monkeypatch, sandbox):
    _use_runner(monkeypatch, TESTS_RESULT, reasons=["injection_signal"])
    rid = client.post("/generate-tests", json={"code": CODE}).json()["request_id"]
    response = client.post(f"/approvals/{rid}", json={"approved": False})
    assert response.status_code == 200
    assert response.json()["result"]["state"] == "rejected"
    assert sandbox.programs == []


def test_a_second_decision_is_refused(monkeypatch, sandbox):
    _use_runner(monkeypatch, TESTS_RESULT, reasons=["injection_signal"])
    rid = client.post("/generate-tests", json={"code": CODE}).json()["request_id"]
    assert client.post(f"/approvals/{rid}", json={"approved": True}).status_code == 200
    again = client.post(f"/approvals/{rid}", json={"approved": True})
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "APPROVAL_ALREADY_DECIDED"
    assert len(sandbox.programs) == 1


def test_unknown_or_malformed_ids_give_404_without_echo(sandbox):
    for bad in ("aaaaaaaaaaaa", "not-an-id-secret"):
        response = client.post(f"/approvals/{bad}", json={"approved": True})
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "APPROVAL_NOT_FOUND"
        assert "not-an-id-secret" not in response.text


def test_devops_approval_is_only_an_acknowledgement(monkeypatch, sandbox):
    _use_runner(monkeypatch, DEVOPS_RESULT, reasons=["devops_blocking"])
    first = client.post("/devops", json={"code": "FROM python:3.11-slim\n"})
    assert first.status_code == 202
    rid = first.json()["request_id"]
    response = client.post(f"/approvals/{rid}", json={"approved": True})
    assert response.status_code == 200
    assert response.json()["result"]["state"] == "approved"
    assert sandbox.programs == []


def test_unknown_reason_strings_are_dropped(monkeypatch, sandbox):
    _use_runner(monkeypatch, TESTS_RESULT, reasons=["injection_signal", "<script>alert(1)</script>"])
    body = client.post("/generate-tests", json={"code": CODE}).json()
    assert body["approval"]["reasons"] == ["injection_signal"]
    assert "<script>" not in str(body)


def test_the_journal_records_the_request_and_the_decision(monkeypatch, sandbox):
    _use_runner(monkeypatch, TESTS_RESULT, reasons=["injection_signal"])
    rid = client.post("/generate-tests", json={"code": CODE}).json()["request_id"]
    client.post(f"/approvals/{rid}", json={"approved": True})
    rows = [r for r in read_recent(20) if r["request_id"] == rid]
    pairs = {(r["action"], r["decision"]) for r in rows}
    assert ("generate_tests", "needs_approval") in pairs
    assert ("approval", "allowed") in pairs
    assert ("execute", "allowed") in pairs


def test_the_body_is_validated(sandbox):
    response = client.post("/approvals/aaaaaaaaaaaa", json={})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_INPUT"