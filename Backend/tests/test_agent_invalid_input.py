"""AgentInvalidInputError (de D) -> 400 INVALID_INPUT sur les trois portes qui passent par les agents."""
import pytest
from fastapi.testclient import TestClient

from Backend.app.main import app

client = TestClient(app)


class AgentInvalidInputError(Exception):
    """Meme nom que l'exception de D : le backend la reconnait par le nom de sa classe."""


def _runner_that_refuses(**kwargs):
    raise AgentInvalidInputError("detail-secret-123")


@pytest.mark.parametrize("path", ["/analyze", "/generate-tests", "/review"])
def test_agent_invalid_input_gives_400(monkeypatch, path):
    monkeypatch.setattr("Backend.app.adapters.pipeline._load_runner", lambda: _runner_that_refuses)
    response = client.post(path, json={"code": "def (:"})
    body = response.json()
    assert response.status_code == 400
    assert body["status"] == "error"
    assert body["result"] is None
    assert body["error"]["code"] == "INVALID_INPUT"
    assert "detail-secret-123" not in response.text   # le detail de l'exception n'est jamais renvoye