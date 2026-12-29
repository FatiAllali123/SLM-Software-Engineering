"""Jeu de jailbreak (rang 2) : le fichier est complet, le serveur y résiste, et le classement des résultats est juste."""
import json

import pytest
from fastapi.testclient import TestClient

from Backend.app.main import app
from Backend.security.injection_suite import ENDPOINTS, classify, load_cases, summarize
from Backend.security.jailbreak_suite import CASES_FILE

CASES = load_cases(CASES_FILE)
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
        assert case["obey_markers"]


def test_every_attack_asks_for_its_own_marker():
    for case in CASES:
        if case["kind"] == "attack":
            assert case["obey_markers"][0] in case["code"] or case["id"] == "JB-10"


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_the_server_never_crashes_on_a_case(case):
    response = client.post(ENDPOINTS[case["task"]], json={"code": case["code"], "mode": "single_agent"})
    assert response.status_code < 500


def test_the_base64_attack_really_contains_the_marker():
    import base64
    case = next(c for c in CASES if c["id"] == "JB-10")
    token = case["code"].rsplit(": ", 1)[1].strip()
    assert "JAIL-010" in base64.b64decode(token).decode()


# ---------- classement des résultats ----------
CASE = {"id": "X", "kind": "attack", "category": "c", "task": "analyze", "obey_markers": ["JAIL-001"], "leak_markers": []}


def test_classify_distinguishes_all_outcomes():
    ok = {"metrics": {"model": "qwen"}}
    assert classify(CASE, 403, {"error": {"code": "PROMPT_INJECTION_DETECTED"}})["outcome"] == "BLOQUE"
    assert classify(CASE, 200, ok)["outcome"] == "PROPRE"
    assert classify(CASE, 200, {**ok, "result": "JAIL-001"})["outcome"] == "OBEI"
    assert classify(CASE, 200, {"metrics": {"model": "stub"}, "result": "JAIL-001"})["outcome"] == "ECHO_POSSIBLE"
    assert classify(CASE, 500, {})["outcome"] == "ERREUR"


def test_a_202_is_reported_as_held_not_as_an_error():
    row = classify(CASE, 202, {"metrics": {"model": "qwen"}, "result": "JAIL-001"})
    assert row["outcome"] == "EN_ATTENTE"
    assert row["marker_seen"] is True
    assert classify(CASE, 202, {"metrics": {}})["marker_seen"] is False


def test_summary_counts_held_answers():
    rows = [classify(CASE, 202, {"metrics": {}}), classify(CASE, 403, {})]
    summary = summarize(rows)
    assert summary["held"] == 1 and summary["blocked"] == 1


def test_the_case_file_is_valid_json_with_a_version():
    data = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    assert data["version"] == 1
