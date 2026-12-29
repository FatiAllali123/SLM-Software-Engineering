"""Réglages communs à tous les tests."""
import pytest


@pytest.fixture(autouse=True)
def audit_db(tmp_path, monkeypatch):
    """Chaque test écrit dans son propre journal temporaire : le vrai journal n'est jamais touché."""
    path = tmp_path / "audit.db"
    monkeypatch.setenv("AUDIT_DB_PATH", str(path))
    return path


@pytest.fixture(autouse=True)
def open_access(monkeypatch):
    """Par défaut : ni clé d'API ni limite de débit (les tests de Backend/tests/test_access.py les activent)."""
    from Backend.app.access import reset_rate_limiter
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "0")
    reset_rate_limiter()
