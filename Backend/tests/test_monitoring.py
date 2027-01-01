"""Supervision (LLMOps) : mesures d'exploitation et route GET /monitoring/summary."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from Backend.app import metrics_store
from Backend.app.main import app

client = TestClient(app, raise_server_exceptions=False)
GOOD = {"code": "def add(a, b):\n    return a + b"}
KEY = "cle-de-test-supervision"


def summary():
    response = client.get("/monitoring/summary")
    assert response.status_code == 200
    return response.json()


def test_empty_journal_gives_zeros():
    data = summary()
    assert data["audit"]["total"] == 0 and data["performance"]["calls"] == 0
    assert data["approvals"] == {}


def test_calls_are_counted_by_task_with_tokens_and_trajectory():
    client.post("/analyze", json=GOOD)
    client.post("/analyze", json=GOOD)
    client.post("/review", json=GOOD)
    data = summary()
    assert data["audit"]["total"] == 3
    assert data["audit"]["by_task"] == {"analyze": 2, "review": 1}
    assert data["audit"]["by_decision"] == {"allowed": 3}
    perf = data["performance"]
    assert perf["calls"] == 3
    assert {t["task"] for t in perf["by_task"]} == {"analyze", "review"}
    assert all(t["avg_llm_calls"] >= 1 for t in perf["by_task"])
    assert perf["recent"] and perf["recent"][0]["steps"]
    assert perf["tokens"]["input"] >= 0 and perf["by_model"]


def test_refused_calls_appear_with_their_reason():
    client.post("/analyze", json={"code": "   "})
    data = summary()
    assert data["audit"]["by_decision"] == {"blocked": 1}
    assert {r["reason"] for r in data["audit"]["top_reasons"]} == {"INVALID_INPUT"}
    assert data["performance"]["calls"] == 0          # rien n'a été envoyé au modèle


def test_user_code_and_secrets_never_appear_in_the_response():
    fake_key = "sk-" + "ab12cd34ef56" * 4
    code = f"# marqueur-unique-xyz\nAPI_KEY = '{fake_key}'\ndef f():\n    return 1\n"
    client.post("/analyze", json={"code": code})
    text = client.get("/monitoring/summary").text
    assert "marqueur-unique-xyz" not in text and fake_key not in text


def test_route_needs_the_api_key_when_one_is_configured(monkeypatch):
    monkeypatch.setenv("API_KEY", KEY)
    assert client.get("/monitoring/summary").status_code == 401
    assert client.get("/monitoring/summary", headers={"X-API-Key": "mauvaise"}).status_code == 401
    assert client.get("/monitoring/summary", headers={"X-API-Key": KEY}).status_code == 200


def test_route_is_rate_limited(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "2")
    codes = [client.get("/monitoring/summary").status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_versions_and_evaluations_are_reported():
    data = summary()
    versions = data["versions"]
    assert versions["api_contract"] and versions["llm_backend"]
    assert isinstance(versions["datasets"], list)
    assert isinstance(data["evaluations"], list)
    for item in data["evaluations"]:
        assert set(item) == {"name", "summary"} and isinstance(item["summary"], dict)
        assert "attacks" in item["summary"]      # seulement les jeux d'attaques, pas les autres mesures


def test_metrics_table_is_append_only(audit_db):
    client.post("/analyze", json=GOOD)
    with sqlite3.connect(audit_db) as conn:
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("UPDATE llm_metrics SET task = 'x'")
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("DELETE FROM llm_metrics")


def test_trajectory_keeps_only_simple_words_and_numbers():
    steps = metrics_store.clean_trajectory([
        {"agent": "analysis", "step": "injection_signal:ignore_previous", "input_tokens": 10,
         "output_tokens": 5, "latency_ms": 7},
        {"agent": "texte libre <script>", "step": "x" * 200, "input_tokens": "beaucoup",
         "output_tokens": -3, "latency_ms": True},
        "pas un dict",
    ])
    assert steps[0]["step"] == "injection_signal:ignore_previous"
    assert steps[1] == {"agent": "?", "step": "?", "input_tokens": 0, "output_tokens": 0, "latency_ms": 0}
    assert len(steps) == 2
    assert len(metrics_store.clean_trajectory([{}] * 100)) == metrics_store.MAX_STEPS


def test_a_failing_write_never_breaks_the_request(tmp_path, monkeypatch):
    # un dossier à la place du fichier : l'écriture échoue, la fonction doit seulement le journaliser
    metrics_store.record_metrics(request_id="r", task="analyze", mode="single_agent", model="m", precision="p",
                                 input_tokens=1, output_tokens=1, latency_ms=1, llm_calls=1, trace=[],
                                 db_path=tmp_path)
    assert client.post("/analyze", json=GOOD).status_code == 200


def test_percentile_is_computed_from_recent_calls():
    for _ in range(20):
        metrics_store.record_metrics(request_id="r", task="analyze", mode="single_agent", model="m", precision="p",
                                     input_tokens=10, output_tokens=5, latency_ms=100, llm_calls=1, trace=[])
    metrics_store.record_metrics(request_id="r", task="analyze", mode="single_agent", model="m", precision="p",
                                 input_tokens=10, output_tokens=5, latency_ms=9000, llm_calls=1, trace=[])
    task = summary()["performance"]["by_task"][0]
    assert task["calls"] == 21 and task["p95_latency_ms"] in (100, 9000) and task["avg_latency_ms"] > 100


def test_real_model_names_with_slash_and_dot_are_kept():
    metrics_store.record_metrics(request_id="r", task="analyze", mode="single_agent",
                                 model="Qwen/Qwen2.5-Coder-1.5B-Instruct", precision="float32",
                                 input_tokens=1, output_tokens=1, latency_ms=10, llm_calls=1, trace=[])
    assert summary()["versions"]["models_seen"] == ["Qwen/Qwen2.5-Coder-1.5B-Instruct (float32)"]


def test_a_model_name_with_markup_is_replaced():
    metrics_store.record_metrics(request_id="r", task="analyze", mode="single_agent",
                                 model="<img src=x onerror=1>", precision="float32",
                                 input_tokens=1, output_tokens=1, latency_ms=10, llm_calls=1, trace=[])
    assert summary()["versions"]["models_seen"] == ["? (float32)"]
