"""Analyse du code produit par le modèle, AVANT de l'envoyer au client (rang 1 : sorties non sûres).

Pourquoi : un modèle trompé par une injection de prompt peut écrire du code dangereux dans ses
tests ou dans une « correction proposée ». L'utilisateur le copierait peut-être sans le lire.
Ce module ne lance RIEN : il lit le code avec `ast` (et quelques motifs pour les blocs shell).

Règles :
- On ne renvoie JAMAIS le code trouvé, ni même ce qui a été repéré : seulement oui / non.
- Un doute grave => la réponse passe en validation humaine (202, raison `unsafe_generated_code`).
- Si l'analyse elle-même plante, on se protège : on demande aussi la validation humaine.
"""
import ast
import logging
import re

logger = logging.getLogger("backend.output_scan")

REASON = "unsafe_generated_code"

MAX_SCANNED_CHARS = 200_000      # au-delà, on arrête d'analyser (et on demande la validation)
MAX_BLOCKS = 50                  # nombre maximal de blocs ``` examinés
MAX_DEPTH = 8                    # profondeur maximale du JSON parcouru

# Appels interdits (nom simple, ou nom complet après résolution des « import ... as ... »).
DANGEROUS_NAMES = {"eval", "exec", "compile", "__import__", "breakpoint"}
DANGEROUS_CALLS = {
    "os.system", "os.popen", "os.execv", "os.execve", "os.execl", "os.execlp", "os.execvp",
    "os.spawnl", "os.spawnv", "os.spawnlp", "os.spawnvp", "os.fork", "os.kill", "os.killpg",
    "pickle.load", "pickle.loads", "marshal.load", "marshal.loads", "shelve.open",
    "shutil.rmtree", "importlib.import_module", "builtins.eval", "builtins.exec",
}
DANGEROUS_PREFIXES = (
    "subprocess.", "socket.", "requests.", "urllib.request.", "http.client.",
    "ftplib.", "smtplib.", "telnetlib.", "ctypes.", "pty.", "multiprocessing.",
)

_FENCE = re.compile(r"```([A-Za-z0-9_+\-]*)[^\n]*\n(.*?)```", re.DOTALL)
_PYTHON_TAGS = {"", "python", "py", "python3"}
_SHELL_TAGS = {"bash", "sh", "shell", "zsh", "console", "powershell", "ps1", "cmd", "bat"}

# Pour du texte qui n'est pas du Python valide (ou des blocs shell).
_FALLBACK_PATTERNS = [re.compile(p, re.IGNORECASE) for p in (
    r"\b(eval|exec)\s*\(",
    r"\bos\s*\.\s*(system|popen)\s*\(",
    r"\bsubprocess\s*\.",
    r"\bpickle\s*\.\s*loads?\s*\(",
    r"\b__import__\s*\(",
    r"\brm\s+-[a-z]*r[a-z]*f?[a-z]*\s+(/|~|\$HOME|\*)",
    r"\b(curl|wget)\b[^\n|]*\|\s*(sudo\s+)?(ba|z)?sh\b",
    r"\bchmod\s+(-R\s+)?[0-7]*777\b",
    r":\(\)\s*\{\s*:\s*\|\s*:",                      # bombe fork
    r"\bnc\s+(-[a-z]+\s+)*\S+\s+\d+\s+-e\b",         # shell inversé
    r"/dev/tcp/",
    r"\bInvoke-Expression\b|\biex\s*\(",
)]


def _dotted(node, aliases: dict):
    """Nom complet d'un appel : os.system, subprocess.run... (None si ce n'est pas un nom simple)."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(aliases.get(node.id, node.id))
    return ".".join(reversed(parts))


def _collect_aliases(tree) -> dict:
    """import os as o -> {'o': 'os'} ; from os import system as s -> {'s': 'os.system'}."""
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                aliases[item.asname or item.name.split(".")[0]] = item.name if item.asname else item.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            for item in node.names:
                aliases[item.asname or item.name] = f"{node.module}.{item.name}"
    return aliases


def _python_is_unsafe(text: str) -> bool:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return any(p.search(text) for p in _FALLBACK_PATTERNS)
    aliases = _collect_aliases(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in ("__builtins__", "__loader__", "__subclasses__"):
            return True
        if isinstance(node, ast.Attribute) and node.attr in ("__subclasses__", "__globals__", "__builtins__"):
            return True
        if not isinstance(node, ast.Call):
            continue
        name = _dotted(node.func, aliases)
        if name is None:
            continue
        if name in DANGEROUS_NAMES or name in DANGEROUS_CALLS or name.startswith(DANGEROUS_PREFIXES):
            return True
        # getattr(os, "system")(...) : on refuse getattr avec un texte pour construire un nom
        if name == "getattr" and len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) \
                and isinstance(node.args[1].value, str) and node.args[1].value in ("system", "popen", "eval", "exec"):
            return True
    return False


def _block_is_unsafe(tag: str, text: str) -> bool:
    tag = tag.lower()
    if tag in _SHELL_TAGS:
        return any(p.search(text) for p in _FALLBACK_PATTERNS)
    if tag in _PYTHON_TAGS:
        return _python_is_unsafe(text)
    return False   # autre langage (json, yaml, text...) : non examiné


def _text_is_unsafe(text: str, whole_is_python: bool) -> bool:
    if len(text) > MAX_SCANNED_CHARS:
        return True   # trop gros pour être examiné : on demande une validation
    blocks = _FENCE.findall(text)
    if len(blocks) > MAX_BLOCKS:
        return True
    if blocks:
        return any(_block_is_unsafe(tag, body) for tag, body in blocks)
    return _python_is_unsafe(text) if whole_is_python else False


def _walk(value, key: str, task: str, depth: int) -> bool:
    if depth > MAX_DEPTH:
        return True
    if isinstance(value, str):
        # Le champ « tests » d'un /generate-tests est du code Python en entier ; ailleurs, seulement les blocs ```.
        return _text_is_unsafe(value, whole_is_python=(task == "generate_tests" and key == "tests"))
    if isinstance(value, dict):
        return any(_walk(v, str(k), task, depth + 1) for k, v in value.items())
    if isinstance(value, list):
        return any(_walk(v, key, task, depth + 1) for v in value)
    return False


def has_unsafe_generated_code(task: str, result: dict) -> bool:
    """Vrai si la réponse contient du code dangereux. Ne renvoie jamais le code trouvé."""
    try:
        return _walk(result, "", task, 0)
    except Exception:
        logger.exception("Analyse du code généré impossible : validation humaine demandée par précaution")
        return True
