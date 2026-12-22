"""Un refus pour injection de prompt est noté « blocked » dans le journal d'audit."""
import sqlite3

from fastapi.testclient import TestClient

from Backend.app.config import get_settings
from Backend.app.main import app

client = TestClient(app)


class PromptInjectionError(Exception):
    """Meme nom que l'exception de D : le backend la reconnait par le nom de sa classe."""


def _runner_that_detects(**kwargs):
    raise PromptInjectionError("detail")


def test_injection_refusal_is_logged_as_blocked(monkeypatch):
    monkeypatch.setattr("Backend.app.adapters.pipeline._load_runner", lambda: _runner_that_detects)
    response = client.post("/analyze", json={"code": "x = 1"})
    assert response.status_code == 403

    connection = sqlite3.connect(get_settings().audit_db_path)
    try:
        decision, reason = connection.execute(
            "SELECT decision, reason FROM audit_log WHERE request_id = ?",
            (response.headers["X-Request-ID"],),
        ).fetchone()
    finally:
        connection.close()
    assert decision == "blocked"
    assert reason.startswith("PROMPT_INJECTION_DETECTED")
