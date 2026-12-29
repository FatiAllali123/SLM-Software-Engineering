"""Informations sur le dépôt, en LECTURE SEULE, pour le serveur MCP : historique git, fichiers modifiés, recherche
dans la documentation.

Tout est local (aucun accès réseau, aucun dépôt distant) et limité au dossier racine du projet. Les seules commandes
lancées sont `git log` et `git diff --name-only`, avec des arguments fixes ou validés, sans shell. Les textes renvoyés
(messages de commit, extraits de documentation) passent par le masquage des secrets en texte libre, et les erreurs ne donnent aucun
détail technique.
"""
import os
import re
import subprocess
from pathlib import Path

from .safe_fs import BLOCKED_DIRS, MAX_BYTES, AccessDenied, mask_free_text, project_root

MAX_COMMITS = 30
MAX_CHANGED = 200
MAX_MATCHES = 20
MAX_FILES_SCANNED = 2000
SNIPPET_CHARS = 160
_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/@^~{}-]*$")
_GIT_ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_PAGER": "cat", "LC_ALL": "C.UTF-8"}


def _git(args: list[str], root: Path) -> str:
    try:
        # stdin=DEVNULL : git ne doit pas hériter du canal stdio utilisé par le serveur MCP (blocage sous Windows).
        done = subprocess.run(["git", "--no-pager", *args], cwd=root, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              check=False, timeout=8, env=_GIT_ENV)
    except (OSError, subprocess.SubprocessError):
        raise FileNotFoundError from None
    if done.returncode != 0:
        raise FileNotFoundError
    return done.stdout


def recent_commits(count: int = 10, root: Path | None = None) -> str:
    """Les derniers commits : « empreinte courte | date | auteur | titre »."""
    root = (root or project_root()).resolve()
    if isinstance(count, bool) or not isinstance(count, int):
        raise AccessDenied()
    count = max(1, min(count, MAX_COMMITS))
    out = _git(["log", f"--max-count={count}", "--date=short", "--no-color", "--format=%h | %ad | %an | %s"], root)
    return mask_free_text(out.strip())


def changed_since(base: str = "origin/main", root: Path | None = None) -> str:
    """Noms des fichiers ajoutés ou modifiés par HEAD depuis la base commune avec `base`."""
    root = (root or project_root()).resolve()
    if not isinstance(base, str) or len(base) > 100 or not _REF.match(base):
        raise AccessDenied()
    out = _git(["diff", "--name-only", "--diff-filter=ACMR", f"{base}...HEAD", "--"], root)
    names = [n for n in out.splitlines() if n][:MAX_CHANGED]
    return "\n".join(names)


def _markdown_files(root: Path):
    scanned = 0
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d.lower() not in BLOCKED_DIRS)
        for name in sorted(files):
            if not name.lower().endswith(".md"):
                continue
            scanned += 1
            if scanned > MAX_FILES_SCANNED:
                return
            path = Path(folder) / name
            if not path.is_symlink() and path.stat().st_size <= MAX_BYTES:
                yield path


def search_docs(query: str, root: Path | None = None) -> str:
    """Cherche un texte (sans casse, pas une expression régulière) dans les fichiers .md du projet."""
    root = (root or project_root()).resolve()
    if not isinstance(query, str) or not 2 <= len(query.strip()) <= 100 or "\x00" in query:
        raise AccessDenied()
    needle = query.strip().lower()
    matches: list[str] = []
    for path in _markdown_files(root):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if needle in line.lower():
                snippet = mask_free_text(line.strip())[:SNIPPET_CHARS]
                matches.append(f"{path.relative_to(root).as_posix()}:{number}: {snippet}")
                if len(matches) >= MAX_MATCHES:
                    return "\n".join(matches)
    return "\n".join(matches)
