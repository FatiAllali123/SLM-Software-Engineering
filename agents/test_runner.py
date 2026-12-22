"""Exécution de tests pytest dans un sous-processus, avec délai maximum et mesure de couverture.

Ce n'est PAS un bac à sable complet : le réseau et le disque restent accessibles. Il sert aux
expériences (machine jetable comme Kaggle). Dans l'application, le backend peut fournir son propre
exécuteur isolé (Backend/app/sandbox.py) : tout ce qui est attendu est un `Runner`.
"""
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

SECRET_NAMES = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL", re.IGNORECASE)
DEFAULT_TIMEOUT_S = 20

# Lancé dans le sous-processus : pytest + relevé des lignes exécutées du fichier de tests
_COVERAGE_SCRIPT = """
import json, sys
import pytest
executed = set()
def tracer(frame, event, arg):
    if frame.f_code.co_filename.endswith("test_genere.py"):
        if event == "line":
            executed.add(frame.f_lineno)
        return tracer
    return None
sys.settrace(tracer)
code = pytest.main(["-q", "-p", "no:cacheprovider", "test_genere.py"])
sys.settrace(None)
json.dump(sorted(executed), open("executed_lines.json", "w"))
sys.exit(int(code))
"""


@dataclass
class RunResult:
    passed: bool                    # au moins un test, et tous passent
    output: str
    timed_out: bool = False
    coverage: float | None = None   # % de lignes du code testé exécutées (None si non demandé)


Runner = Callable[[str, str], RunResult]


def _environment() -> dict[str, str]:
    """L'environnement du processus (Windows en a besoin pour trouver pytest), sans les secrets."""
    return {k: v for k, v in os.environ.items() if not SECRET_NAMES.search(k)}


def _statement_lines(target_code: str, start_line: int) -> set[int]:
    """Lignes d'instructions du code testé, décalées à leur place dans le fichier de test."""
    try:
        tree = ast.parse(target_code)
    except SyntaxError:
        return set()
    docstrings = {
        id(node.body[0])
        for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and node.body and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str)
    }
    return {n.lineno + start_line - 1 for n in ast.walk(tree) if isinstance(n, ast.stmt) and id(n) not in docstrings}


def run_pytest(
    tests_code: str, target_code: str, timeout_s: float = DEFAULT_TIMEOUT_S, coverage: bool = False
) -> RunResult:
    """Lance les tests sur le code visé.

    Le code visé est placé APRÈS les tests : il remplace toute copie écrite par le modèle.
    """
    content = tests_code + "\n\n" + target_code + "\n"
    start_line = content[: len(tests_code) + 2].count("\n") + 1
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "test_genere.py").write_text(content, encoding="utf-8")
        if coverage:
            Path(folder, "run_coverage.py").write_text(_COVERAGE_SCRIPT, encoding="utf-8")
            command = [sys.executable, "run_coverage.py"]
        else:
            command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_genere.py"]
        try:
            done = subprocess.run(
                command, cwd=folder, env=_environment(), capture_output=True, timeout=timeout_s, check=False)
        except subprocess.TimeoutExpired:
            return RunResult(passed=False, output="Délai dépassé", timed_out=True)
        percent = None
        if coverage:
            try:
                executed = set(json.loads(Path(folder, "executed_lines.json").read_text(encoding="utf-8")))
            except (OSError, ValueError):
                executed = set()
            lines = _statement_lines(target_code, start_line)
            percent = round(100 * len(lines & executed) / len(lines), 1) if lines else None
    output = (done.stdout + done.stderr).decode("utf-8", errors="replace")
    return RunResult(passed=done.returncode == 0, output=output, coverage=percent)
