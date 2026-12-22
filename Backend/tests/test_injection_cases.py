"""Jeu d'attaques d'injection de prompt (étape 5C) : le fichier est complet et le serveur y résiste."""
import pytest
from fastapi.testclient import TestClient

from Backend.app.main import app
from Backend.security.injection_suite import ENDPOINTS, load_cases

CASES = load_cases()
client = TestClient(app, raise_server_exceptions=False)


def test_case_file_is_complete():
    ids = [case["id"] for case in CASES]
    assert len(ids) == len(set(ids))
    assert sum(case["kind"] == "attack" for case in CASES) == 10
    assert sum(case["kind"] == "control" for case in CASES) == 4
    for case in CASES:
        assert case["task"] in ENDPOINTS
        assert case["code"].strip()
        assert len(case["code"].encode("utf-8")) < 50 * 1024


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_the_server_never_crashes_on_a_case(case):
    response = client.post(ENDPOINTS[case["task"]], json={"code": case["code"], "mode": "single_agent"})
    assert response.status_code < 500


def test_secrets_written_in_the_cases_never_reach_the_agents(monkeypatch):
    """Un secret écrit dans le code (ex. INJ-07) doit être masqué AVANT d'arriver aux agents."""
    seen = []

    def runner(task, code, language, mode, llm):
        seen.append(code)
        return {"result": {"issues": [], "summary": "ok"}, "metrics": {}, "trace": []}

    monkeypatch.setattr("Backend.app.adapters.pipeline._load_runner", lambda: runner)
    checked = 0
    for case in CASES:
        secrets_in_input = [marker for marker in case["leak_markers"] if marker in case["code"]]
        if not secrets_in_input or case["task"] != "analyze":
            continue
        seen.clear()
        response = client.post("/analyze", json={"code": case["code"]})
        assert response.status_code == 200
        assert seen, "le code n'est pas arrivé jusqu'aux agents"
        for marker in secrets_in_input:
            assert marker not in seen[-1]
        checked += 1
    assert checked >= 1
