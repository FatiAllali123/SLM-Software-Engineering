"""Lecture de fichiers sécurisée (lecture seule) pour le serveur MCP.

Règles : tout reste DANS le dossier racine du projet (chemins résolus, liens symboliques compris),
aucun chemin absolu ni lecteur Windows, fichiers sensibles exclus, seulement quelques extensions (et le nom exact « Dockerfile »),
taille limitée, secrets masqués dans le texte renvoyé, erreurs sans détail technique.
"""
import os
from pathlib import Path, PurePosixPath, PureWindowsPath

from .security import SecretFilter

MAX_BYTES = 100 * 1024          # 100 Ko par fichier
MAX_ENTRIES = 200               # nombre de noms renvoyés par list_files
ALLOWED_SUFFIXES = {".py", ".md", ".txt", ".rst", ".json", ".yaml", ".yml", ".toml"}
ALLOWED_NAMES = {"dockerfile"}   # noms exacts sans extension (pas de Dockerfile.dev, pas de .exe)
BLOCKED_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", ".ssh", ".aws", "data"}
BLOCKED_NAMES = {".env", ".env.local", ".netrc", "id_rsa", "id_ed25519", "credentials"}


class AccessDenied(Exception):
    """Accès refusé. Le message est volontairement générique (jamais le chemin demandé)."""

    def __init__(self):
        super().__init__("accès refusé")


def project_root() -> Path:
    return Path(os.getenv("MCP_ROOT") or Path(__file__).resolve().parents[1]).resolve()


def _is_sensitive(candidate: Path, root: Path) -> bool:
    parts = [p.lower() for p in candidate.relative_to(root).parts]
    return any(p in BLOCKED_DIRS for p in parts[:-1]) or candidate.name.lower() in BLOCKED_NAMES or (
        candidate.is_dir() and candidate.name.lower() in BLOCKED_DIRS
    )


def resolve_inside_root(relative: str, root: Path | None = None) -> Path:
    root = (root or project_root()).resolve()
    if not isinstance(relative, str) or not relative or len(relative) > 300 or "\x00" in relative:
        raise AccessDenied()
    windows = PureWindowsPath(relative)
    if (
        windows.drive                      # C:\... , C:..., \\serveur\partage
        or windows.root                    # \dossier
        or PurePosixPath(relative).is_absolute()
        or relative.startswith("~")
    ):
        raise AccessDenied()
    if ".." in windows.parts:               # remontée de dossier, avec / ou \ (valable sous Windows et Linux)
        raise AccessDenied()
    candidate = (root / relative).resolve()   # suit les liens symboliques
    if not candidate.is_relative_to(root):
        raise AccessDenied()
    if candidate != root and _is_sensitive(candidate, root):
        raise AccessDenied()
    return candidate


def safe_read_file(path: str, root: Path | None = None) -> str:
    root = (root or project_root()).resolve()
    candidate = resolve_inside_root(path, root)
    if candidate.suffix.lower() not in ALLOWED_SUFFIXES and candidate.name.lower() not in ALLOWED_NAMES:
        raise AccessDenied()
    if not candidate.is_file():
        raise FileNotFoundError()
    if candidate.stat().st_size > MAX_BYTES:
        raise AccessDenied()
    text = candidate.read_text(encoding="utf-8", errors="replace")
    masked, _ = SecretFilter.sanitize(text)
    return masked


def safe_list_files(directory: str = ".", root: Path | None = None) -> str:
    root = (root or project_root()).resolve()
    candidate = resolve_inside_root(directory, root)
    if not candidate.is_dir():
        raise FileNotFoundError()
    names = []
    for entry in sorted(candidate.iterdir(), key=lambda p: p.name.lower()):
        if entry.name.lower() in BLOCKED_DIRS or entry.name.lower() in BLOCKED_NAMES:
            continue
        names.append(entry.name + ("/" if entry.is_dir() else ""))
        if len(names) >= MAX_ENTRIES:
            break
    return "\n".join(names)
