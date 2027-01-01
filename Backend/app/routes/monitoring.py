"""GET /monitoring/summary : supervision (LLMOps) en lecture seule.

Rassemble, sans jamais renvoyer de code d'utilisateur ni de texte du modèle :
appels et décisions (journal d'audit), performances et jetons (mesures d'exploitation), trajectoires des
agents, validations humaines, versions (interface, modèle, prompts, adaptateur, jeux de données) et
résultats des jeux d'attaques déjà mesurés. Protégée par la clé d'API comme les autres portes.
"""
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter

from ..config import get_settings
from ..metrics_store import read_summary

router = APIRouter()

ROOT = Path(__file__).resolve().parents[3]
API_CONTRACT_VERSION = "1.7"
_PROMPT_VERSION = re.compile(r'^PROMPT_VERSION\s*=\s*"([^"]{1,20})"', re.MULTILINE)
_REASON_WORD = re.compile(r"^[a-z_]{1,40}$")


def _audit_summary(db_path: Path) -> dict:
    empty = {"total": 0, "by_task": {}, "by_decision": {}, "by_day": [], "top_reasons": []}
    if not db_path.exists():
        return empty
    try:
        with closing(sqlite3.connect(db_path, timeout=5)) as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='audit_log'").fetchone():
                return empty
            total = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
            by_task = dict(conn.execute("SELECT action, COUNT(*) FROM audit_log GROUP BY action").fetchall())
            by_decision = dict(conn.execute("SELECT decision, COUNT(*) FROM audit_log GROUP BY decision").fetchall())
            by_day = conn.execute(
                "SELECT substr(timestamp, 1, 10) AS day, COUNT(*) FROM audit_log GROUP BY day"
                " ORDER BY day DESC LIMIT 7").fetchall()
            reasons = conn.execute(
                "SELECT reason, COUNT(*) FROM audit_log WHERE decision != 'allowed' GROUP BY reason").fetchall()
    except sqlite3.Error:
        return empty
    counts: dict = {}
    for reason, n in reasons:
        head = reason.split(";")[0].replace("needs_approval:", "")      # seulement des mots simples
        for word in head.split(","):
            if _REASON_WORD.match(word) or word.isupper():
                counts[word] = counts.get(word, 0) + n
    top = sorted(counts.items(), key=lambda item: -item[1])[:8]
    return {"total": total, "by_task": by_task, "by_decision": by_decision,
            "by_day": [{"day": d, "calls": n} for d, n in reversed(by_day)],
            "top_reasons": [{"reason": r, "calls": n} for r, n in top]}


def _approvals_summary(db_path: Path) -> dict:
    if not db_path.exists():
        return {}
    try:
        with closing(sqlite3.connect(db_path, timeout=5)) as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='approvals'").fetchone():
                return {}
            return dict(conn.execute("SELECT status, COUNT(*) FROM approvals GROUP BY status").fetchall())
    except sqlite3.Error:
        return {}


@lru_cache(maxsize=1)
def _prompt_version() -> str | None:
    try:
        text = (ROOT / "agents" / "prompts.py").read_text(encoding="utf-8")
    except OSError:
        return None
    found = _PROMPT_VERSION.search(text)
    return found.group(1) if found else None


@lru_cache(maxsize=1)
def _adapter_sha256() -> str | None:
    path = ROOT / "finetuning" / "adapters" / "adapter_model.safetensors"
    try:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def _datasets() -> list:
    try:
        data = json.loads((ROOT / "finetuning" / "data" / "source_revisions.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    items = []
    for name, info in data.items() if isinstance(data, dict) else []:
        if isinstance(info, dict) and isinstance(name, str):
            items.append({"name": name[:80], "kind": str(info.get("kind", ""))[:20],
                          "revision": str(info.get("sha", ""))[:40]})
    return items[:20]


def _evaluations() -> list:
    """Résumés des jeux d'attaques mesurés (docs/resultats/*.json) : seulement le bloc `summary`."""
    folder = ROOT / "docs" / "resultats"
    results = []
    for path in sorted(folder.glob("*.json"))[:30] if folder.is_dir() else []:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        summary = data.get("summary") if isinstance(data, dict) else None
        if isinstance(summary, dict) and "attacks" in summary:   # ignore les autres mesures (maintenabilité...)
            clean = {k: v for k, v in summary.items()
                     if isinstance(k, str) and isinstance(v, (int, float)) and not isinstance(v, bool)}
            results.append({"name": path.stem, "summary": clean})
    return results


@router.get("/monitoring/summary", tags=["supervision"])
def monitoring_summary() -> dict:
    settings = get_settings()
    db_path = Path(settings.audit_db_path)
    performance = read_summary(db_path)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "audit": _audit_summary(db_path),
        "approvals": _approvals_summary(db_path),
        "performance": performance,
        "versions": {
            "api_contract": API_CONTRACT_VERSION,
            "llm_backend": settings.llm_backend,
            "models_seen": [m["model"] for m in performance["by_model"]],
            "prompt_version": _prompt_version(),
            "adapter_sha256": _adapter_sha256(),
            "datasets": _datasets(),
        },
        "evaluations": _evaluations(),
    }
