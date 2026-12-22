"""PromptInjectionError (de D) -> 403 PROMPT_INJECTION_DETECTED sur les trois portes des agents."""
import pytest
from fastapi.testclient import TestClient

from Backend.app.main import app

client = TestClient(app)


class PromptInjectionError(Exception):
    """Meme nom que l'exception de D : le backend la reconnait par le nom de sa classe."""

    def __init__(self, message):
        super().__init__(message)
        self.code = "PROMPT_INJECTION_DETECTED"


def _runner_that_detects(**kwargs):
    raise PromptInjectionError("Motif interdit : (?i)detail-du-filtre-123")


@pytest.mark.parametrize("path", ["/analyze", "/generate-tests", "/review"])
def test_prompt_injection_gives_403_blocked(monkeypatch, path):
    monkeypatch.setattr("Backend.app.adapters.pipeline._load_runner", lambda: _runner_that_detects)
    response = client.post(path, json={"code": "x = 1"})
    body = response.json()
    assert response.status_code == 403
    assert body["status"] == "blocked"
    assert body["result"] is None
    assert body["error"]["code"] == "PROMPT_INJECTION_DETECTED"
    assert "detail-du-filtre-123" not in response.text