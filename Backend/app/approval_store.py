"""Validations humaines en attente (SQLite, dans le même fichier que le journal d'audit).

Le journal d'audit est en ajout seul : l'ÉTAT d'une validation (attente, approuvée, refusée,
exécutée) est donc dans une table à part, qui peut changer.
On ne stocke jamais le code de l'utilisateur : seulement le programme de tests produit
par le modèle (déjà passé par le filtre de secrets).
"""
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS approvals (
    request_id  TEXT PRIMARY KEY,
    task        TEXT NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('pending','approved','rejected','executed')),
    reasons     TEXT NOT NULL,
    payload     TEXT,
    created_at  TEXT NOT NULL,
    decided_at  TEXT
);
"""

# Lanceur ajouté après les tests générés : il appelle chaque fonction test_* (tests simples, sans fixtures).
RUNNER = '''

# --- lanceur ajouté par le backend ---
import sys as _sys
_failed = 0
for _name, _fn in list(globals().items()):
    if _name.startswith("test_") and callable(_fn):
        try:
            _fn()
            print("PASS", _name)
        except Exception as _exc:
            _failed += 1
            print("FAIL", _name, type(_exc).__name__)
_sys.exit(1 if _failed else 0)
'''


def build_test_program(code: str, tests: str) -> str:
    """Code (déjà filtré) + tests générés + lanceur : un seul programme pour le bac à sable."""
    return code + "\n\n" + tests + RUNNER


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _connect(db_path=None) -> sqlite3.Connection:
    path = Path(db_path or get_settings().audit_db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5)
    conn.executescript(SCHEMA)
    return conn


def create_pending(request_id: str, task: str, reasons: list, payload=None, db_path=None) -> None:
    with closing(_connect(db_path)) as conn:
        with conn:
            conn.execute(
                "INSERT OR IGNORE INTO approvals (request_id, task, status, reasons, payload, created_at)"
                " VALUES (?, ?, 'pending', ?, ?, ?)",
                (request_id, task, ",".join(reasons), payload, _now()),
            )


def get(request_id: str, db_path=None):
    with closing(_connect(db_path)) as conn:
        row = conn.execute(
            "SELECT request_id, task, status, reasons, payload FROM approvals WHERE request_id = ?",
            (request_id,),
        ).fetchone()
    if row is None:
        return None
    return dict(zip(("request_id", "task", "status", "reasons", "payload"), row))


def decide(request_id: str, new_status: str, db_path=None) -> bool:
    """Passe de 'pending' à 'approved' ou 'rejected'. Faux si la validation n'était plus en attente."""
    with closing(_connect(db_path)) as conn:
        with conn:
            cur = conn.execute(
                "UPDATE approvals SET status = ?, decided_at = ? WHERE request_id = ? AND status = 'pending'",
                (new_status, _now(), request_id),
            )
            return cur.rowcount == 1


def mark_executed(request_id: str, db_path=None) -> None:
    with closing(_connect(db_path)) as conn:
        with conn:
            conn.execute(
                "UPDATE approvals SET status = 'executed' WHERE request_id = ? AND status = 'approved'",
                (request_id,),
            )