"""Tests de POST /devops."""
import inspect

import pytest
from fastapi.testclient import TestClient

from Backend.app.adapters.pipeline import _fake_pipeline
from Backend.app.config import get_settings
from Backend.app.main import app

client = TestClient(app)

DOCKERFILE = "FROM python:3.11-slim\nRUN pip install flask\nCMD [\"python\", \"app.py\"]\n"


def _use_fake_runner(monkeypatch, seen=None):
    """Branche le faux pipeline et note ce qu'il reçoit."""
    params = inspect.signature(_fake_pipeline).parameters

    def runner(**kwargs):
        if seen is not None:
            seen.update(kwargs)
        return _fake_pipeline(**{k: v for k, v in kwargs.items() if k in params})

    monkeypatch.setattr("Backend.app.adapters.pipeline._load_runner", lambda: runner)


def test_devops_ok(monkeypatch):
    _use_fake_runner(monkeypatch)
    response = client.post("/devops", json={"code": DOCKERFILE})
    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "ok"
    assert body["task"] == "devops"
    assert body["result"]["kind"] == "dockerfile"
    assert body["result"]["verdict"] == "warning"
    assert isinstance(body["result"]["findings"], list)
    assert body["metrics"]["llm_calls"] == 1


def test_secret_in_dockerfile_is_masked_before_the_model(monkeypatch):
    seen = {}
    _use_fake_runner(monkeypatch, seen)
    secret = "ghp_" + "A1b2C3d4E5" * 3 + "A1b2C3"   # faux secret construit à l'exécution
    code = DOCKERFILE + f"ENV GITHUB_TOKEN={secret}\n"
    response = client.post("/devops", json={"code": code})
    assert response.status_code == 200
    assert secret not in str(seen.get("code", ""))
    assert secret not in response.text


@pytest.mark.parametrize("path", ["/analyze", "/generate-tests", "/review", "/execute"])
def test_devops_language_is_reserved_to_the_devops_route(path):
    response = client.post(path, json={"code": "print(1)", "language": "devops"})
    body = response.json()
    assert response.status_code == 400
    assert body["error"]["code"] == "INVALID_INPUT"


def test_devops_route_refuses_other_languages():
    response = client.post("/devops", json={"code": DOCKERFILE, "language": "python"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_devops_empty_content_is_refused():
    response = client.post("/devops", json={"code": "   \n"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_devops_too_large_is_refused():
    big = "# x\n" * (get_settings().max_code_bytes // 4 + 10)
    response = client.post("/devops", json={"code": big})
    assert response.status_code in (400, 413)
    assert response.json()["error"]["code"] == "CODE_TOO_LARGE"


class PromptInjectionError(Exception):
    """Même nom que l'exception de D : le backend la reconnaît par le nom de sa classe."""


def test_devops_prompt_injection_gives_403(monkeypatch):
    def runner(**kwargs):
        raise PromptInjectionError("detail-secret-123")

    monkeypatch.setattr("Backend.app.adapters.pipeline._load_runner", lambda: runner)
    response = client.post("/devops", json={"code": DOCKERFILE})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PROMPT_INJECTION_DETECTED"
    assert "detail-secret-123" not in response.text


def test_devops_invalid_pipeline_result_gives_500(monkeypatch):
    def runner(**kwargs):
        return {"result": {"kind": "dockerfile"}, "metrics": {}, "trace": []}   # verdict et summary manquent

    monkeypatch.setattr("Backend.app.adapters.pipeline._load_runner", lambda: runner)
    response = client.post("/devops", json={"code": DOCKERFILE})
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"


def test_unquoted_password_in_env_is_masked_before_the_agent(monkeypatch):
    seen = {}
    _use_fake_runner(monkeypatch, seen)
    value = "valeur-de-" + "demonstration"   # faux secret construit à l'exécution
    response = client.post("/devops", json={"code": DOCKERFILE + f"ENV DB_PASSWORD={value}\n"})
    assert response.status_code == 200
    assert value not in str(seen.get("code", ""))
    assert value not in response.text


def test_yaml_token_is_masked_before_the_agent(monkeypatch):
    seen = {}
    _use_fake_runner(monkeypatch, seen)
    value = "valeur-de-" + "demonstration"
    response = client.post("/devops", json={"code": f"env:\n  TOKEN: {value}\n"})
    assert response.status_code == 200
    assert value not in str(seen.get("code", ""))
    assert value not in response.text