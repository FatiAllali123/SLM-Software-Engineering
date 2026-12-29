"""Mesures d'exploitation du modèle (LLMOps) : une ligne par appel qui a utilisé le pipeline.

Même fichier SQLite que le journal d'audit, table à part, en ajout seul (comme le journal).
On y garde seulement des NOMBRES et des noms de tâches, de modèles et d'étapes d'agents : jamais le code
de l'utilisateur, jamais le texte du modèle. Les noms d'étapes sont filtrés (mots simples seulement).
Si l'écriture échoue, la requête n'est pas bloquée (même choix que pour le journal).
"""
import json
import logging
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .config import get_settings

logger = logging.getLogger("backend.metrics")

SCHEMA = """
CREATE TABLE IF NOT EXISTS llm_metrics (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp     TEXT    NOT NULL,
    request_id    TEXT    NOT NULL,
    task          TEXT    NOT NULL,
    mode          TEXT    NOT NULL,
    model         TEXT    NOT NULL,
    precision     TEXT    NOT NULL,
    input_tokens  INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    latency_ms    INTEGER NOT NULL,
    llm_calls     INTEGER NOT NULL,
    trajectory    TEXT    NOT NULL
);
CREATE TRIGGER IF NOT EXISTS metrics_no_update BEFORE UPDATE ON llm_metrics
BEGIN SELECT RAISE(ABORT, 'journal en ajout seulement'); END;
CREATE TRIGGER IF NOT EXISTS metrics_no_delete BEFORE DELETE ON llm_metrics
BEGIN SELECT RAISE(ABORT, 'journal en ajout seulement'); END;
"""

_WORD = re.compile(r"^[A-Za-z0-9_:\- ]{1,60}$")
# Nom de modèle : accepte aussi « / » et « . » (ex. Qwen/Qwen2.5-Coder-1.5B-Instruct) ; jamais de HTML ni de retour à la ligne.
_MODEL = re.compile(r"^[A-Za-z0-9_:\-./+ ]{1,80}$")
MAX_STEPS = 30
RECENT_LIMIT = 5000      # nombre de lignes lues pour les moyennes et les centiles


def _path(db_path=None) -> Path:
    path = Path(db_path or get_settings().audit_db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _small_int(value) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 10**9 else 0


def _model(value) -> str:
    return value if isinstance(value, str) and _MODEL.match(value) else "?"


def _word(value) -> str:
    return value if isinstance(value, str) and _WORD.match(value) else "?"


def clean_trajectory(trace) -> list:
    """Étapes des agents : seulement des mots simples et des nombres (jamais de texte libre)."""
    if not isinstance(trace, list):
        return []
    steps = []
    for entry in trace[:MAX_STEPS]:
        if not isinstance(entry, dict):
            continue
        steps.append({
            "agent": _word(entry.get("agent")),
            "step": _word(entry.get("step")),
            "input_tokens": _small_int(entry.get("input_tokens")),
            "output_tokens": _small_int(entry.get("output_tokens")),
            "latency_ms": _small_int(entry.get("latency_ms")),
        })
    return steps


def record_metrics(*, request_id, task, mode, model, precision, input_tokens, output_tokens,
                   latency_ms, llm_calls, trace, db_path=None) -> None:
    """Ajoute une ligne. Ne lève jamais d'exception : une panne d'écriture est seulement journalisée."""
    try:
        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        with closing(sqlite3.connect(_path(db_path), timeout=5)) as conn:
            conn.executescript(SCHEMA)
            with conn:
                conn.execute(
                    "INSERT INTO llm_metrics (timestamp, request_id, task, mode, model, precision, input_tokens,"
                    " output_tokens, latency_ms, llm_calls, trajectory) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (timestamp, str(request_id)[:64], _word(task), _word(mode), _model(model), _word(precision),
                     _small_int(input_tokens), _small_int(output_tokens), _small_int(latency_ms),
                     _small_int(llm_calls), json.dumps(clean_trajectory(trace))),
                )
    except Exception:   # noqa: BLE001 - la mesure ne doit jamais faire échouer la requête
        logger.exception("Impossible d'écrire la mesure d'exploitation")


def _percentile(values: list, fraction: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(fraction * len(ordered)))]


def read_summary(db_path=None) -> dict:
    """Moyennes par tâche, jetons, répartition par modèle, dernières trajectoires."""
    path = Path(db_path or get_settings().audit_db_path)
    empty = {"calls": 0, "by_task": [], "by_model": [], "tokens": {"input": 0, "output": 0}, "recent": []}
    if not path.exists():
        return empty
    try:
        with closing(sqlite3.connect(path, timeout=5)) as conn:
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='llm_metrics'").fetchone()
            if not exists:
                return empty
            rows = conn.execute(
                "SELECT timestamp, request_id, task, mode, model, precision, input_tokens, output_tokens,"
                " latency_ms, llm_calls, trajectory FROM llm_metrics ORDER BY id DESC LIMIT ?", (RECENT_LIMIT,)
            ).fetchall()
    except sqlite3.Error:
        logger.exception("Lecture des mesures impossible")
        return empty

    by_task: dict = {}
    by_model: dict = {}
    total_in = total_out = 0
    for _, _, task, _, model, precision, tin, tout, latency, calls, _ in rows:
        bucket = by_task.setdefault(task, {"latencies": [], "input": 0, "output": 0, "llm_calls": 0})
        bucket["latencies"].append(latency)
        bucket["input"] += tin
        bucket["output"] += tout
        bucket["llm_calls"] += calls
        key = f"{model} ({precision})"
        by_model[key] = by_model.get(key, 0) + 1
        total_in += tin
        total_out += tout

    tasks = []
    for task, b in sorted(by_task.items()):
        n = len(b["latencies"])
        tasks.append({"task": task, "calls": n,
                      "avg_latency_ms": round(sum(b["latencies"]) / n),
                      "p95_latency_ms": _percentile(b["latencies"], 0.95),
                      "avg_input_tokens": round(b["input"] / n), "avg_output_tokens": round(b["output"] / n),
                      "avg_llm_calls": round(b["llm_calls"] / n, 2)})
    recent = []
    for timestamp, request_id, task, mode, _, _, _, _, latency, _, trajectory in rows[:10]:
        try:
            steps = json.loads(trajectory)
        except ValueError:
            steps = []
        recent.append({"timestamp": timestamp, "request_id": request_id, "task": task, "mode": mode,
                       "latency_ms": latency, "steps": steps})
    return {"calls": len(rows), "by_task": tasks,
            "by_model": [{"model": k, "calls": v} for k, v in sorted(by_model.items())],
            "tokens": {"input": total_in, "output": total_out}, "recent": recent}
