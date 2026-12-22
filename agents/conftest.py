"""Les tests ne doivent pas écrire dans le vrai dossier logs/."""
import pytest

from . import pipeline
from .logger import AgentLogger


@pytest.fixture(autouse=True)
def _isolated_agent_logs(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "logger", AgentLogger(log_dir=str(tmp_path / "logs")))
