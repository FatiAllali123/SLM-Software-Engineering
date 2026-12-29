"""Outils de développement en LECTURE SEULE pour le serveur MCP : tests, base de données, DevOps, tickets.

- tests : lus par analyse du code (ast), jamais exécutés ; les derniers échecs viennent du cache de pytest ;
- base de données : SQLite ouvert en lecture seule, SCHÉMA uniquement (aucune ligne de données) ;
- DevOps : les contrôles déterministes de `devops_checks` sur un fichier du projet ;
- tickets : issues publiques GitHub d'un seul dépôt, seulement si AGENT_MCP_ISSUES_REPO=« propriétaire/nom » est
  défini. Sans jeton, sans le corps des tickets. Un titre qui ressemble à une injection de prompt est retiré.
"""
import ast
import json
import os
import re
import sqlite3
import urllib.error
import urllib.request
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

from .devops_checks import detect_kind, run_devops_checks
from .injection_filter import InjectionFilter, PromptInjectionError
from .safe_fs import BLOCKED_DIRS, MAX_BYTES, AccessDenied, mask_free_text, project_root, resolve_inside_root

MAX_LINES = 100
DB_SUFFIXES = {".db", ".sqlite", ".sqlite3"}
_REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}$")


def list_tests(directory: str = ".", root: Path | None = None) -> str:
    """« fichier : N tests (noms) », puis les tests en échec au dernier lancement de pytest."""
    root = (root or project_root()).resolve()
    base = resolve_inside_root(directory, root)
    if not base.is_dir():
        raise FileNotFoundError
    lines = []
    for folder, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d.lower() not in BLOCKED_DIRS and not d.startswith(".venv"))
        for name in sorted(files):
            path = Path(folder) / name
            if not (name.startswith("test_") and name.endswith(".py")) or path.is_symlink():
                continue
            if path.stat().st_size > MAX_BYTES or len(lines) >= MAX_LINES:
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8-sig", errors="replace"))
            except (SyntaxError, ValueError):
                lines.append(f"{path.relative_to(root).as_posix()} : illisible")
                continue
            names = [n.name for n in ast.walk(tree)
                     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_")]
            shown = ", ".join(names[:5]) + (", …" if len(names) > 5 else "")
            lines.append(f"{path.relative_to(root).as_posix()} : {len(names)} tests ({shown})")
    cache = root / ".pytest_cache" / "v" / "cache" / "lastfailed"
    try:
        failed = list(json.loads(cache.read_text(encoding="utf-8")))[:20]
    except (OSError, ValueError):
        failed = []
    if failed:
        lines.append("Échecs enregistrés par pytest : " + ", ".join(failed))
    return mask_free_text("\n".join(lines))


def database_schema(path: str, root: Path | None = None) -> str:
    """Tables, vues et index d'une base SQLite du projet (définitions seulement, jamais les données)."""
    root = (root or project_root()).resolve()
    target = resolve_inside_root(path, root)
    if target.suffix.lower() not in DB_SUFFIXES:
        raise AccessDenied()
    if not target.is_file():
        raise FileNotFoundError
    try:
        with closing(sqlite3.connect(f"{target.as_uri()}?mode=ro", uri=True, timeout=2)) as db:
            rows = db.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY type, name "
                              "LIMIT ?", (MAX_LINES,)).fetchall()
    except sqlite3.Error:
        raise FileNotFoundError from None
    return mask_free_text(";\n".join(row[0] for row in rows))


def devops_report(path: str, root: Path | None = None) -> str:
    """Problèmes d'un Dockerfile, d'un workflow ou d'un requirements.txt du projet."""
    root = (root or project_root()).resolve()
    target = resolve_inside_root(path, root)
    name = target.name.lower()
    if name != "dockerfile" and target.suffix.lower() not in {".yml", ".yaml", ".txt"}:
        raise AccessDenied()
    if not target.is_file():
        raise FileNotFoundError
    if target.stat().st_size > MAX_BYTES:
        raise AccessDenied()
    text = target.read_text(encoding="utf-8", errors="replace")
    kind = "requirements" if name.startswith("requirements") else detect_kind(text)
    if kind not in ("dockerfile", "workflow", "requirements"):
        raise AccessDenied()
    findings, _ = run_devops_checks(text, kind)
    lines = [f"{f['severity']} | {f['rule']} | ligne {f['line']} | {f['message']}" for f in findings[:MAX_LINES]]
    return mask_free_text("\n".join(lines) or "Aucun problème détecté.")


def _fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                                   "User-Agent": "slm-agents"})
    with urllib.request.urlopen(request, timeout=8) as response:  # hôte fixe : api.github.com
        return response.read(2_000_000)


def _suspicious(text: str) -> bool:
    """Signal ou refus ferme du filtre d'injection."""
    try:
        return bool(InjectionFilter.scan(text))
    except PromptInjectionError:
        return True


def list_issues(state: str = "open", fetch: Callable[[str], bytes] = _fetch) -> str:
    """Les tickets du dépôt autorisé : « #numéro | état | étiquettes | titre ». Contenu externe non fiable."""
    repo = os.getenv("AGENT_MCP_ISSUES_REPO", "")
    if state not in ("open", "closed", "all") or not _REPO.match(repo) or ".." in repo:
        raise AccessDenied()
    try:
        items = json.loads(fetch(f"https://api.github.com/repos/{repo}/issues?state={state}&per_page=30"))
        lines = []
        for item in items:
            if "pull_request" in item:
                continue
            title = " ".join(str(item["title"]).split())[:200]
            labels = ", ".join(str(label["name"])[:40] for label in item.get("labels", [])) or "-"
            if _suspicious(f"{title}\n{labels}"):
                title, labels = "[titre retiré : injection de prompt suspectée]", "-"
            lines.append(f"#{int(item['number'])} | {item['state']} | {labels} | {title}")
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError):
        raise FileNotFoundError from None
    return mask_free_text("\n".join(lines))
