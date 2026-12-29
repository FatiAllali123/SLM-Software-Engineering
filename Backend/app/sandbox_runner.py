"""Exécuteur de tests dans le bac à sable : lance les tests pytest générés ET mesure la couverture.

C'est l'« exécuteur isolé » que l'agent de débogage de D attend (type `Runner` de agents/test_runner.py :
`runner(tests, code) -> RunResult`). Tout passe par sandbox.run_code : aucun réseau, mémoire limitée,
système de fichiers en lecture seule, jamais sur l'ordinateur. Sans Docker : SANDBOX_ERROR.

Convention de D conservée : le code testé est placé APRÈS les tests dans un seul fichier (il remplace donc
toute copie écrite par le modèle). La couverture compte les lignes d'instructions du code testé seulement.

Limite connue : le code testé et les tests tournent dans le même processus que le script qui mesure.
Un code hostile peut donc fausser le chiffre de couverture affiché (il reste enfermé dans le conteneur) :
c'est une mesure indicative, pas une preuve.
"""
import json
import re
from dataclasses import dataclass
from typing import Optional

from .config import get_settings
from .output_scan import has_unsafe_generated_code
from .sandbox import run_code
from .secret_filter import mask_secrets

MARKER = "@@COVERAGE@@"
_MARKER_LINE = re.compile(r"^" + re.escape(MARKER) + r"(\{.*\})\s*$", re.MULTILINE)
OUTPUT_LIMIT_CHARS = 4000
REFUSED_MESSAGE = "Tests non exécutés : le code des tests a été jugé dangereux."

# Script exécuté DANS le conteneur (python -I -). Il écrit le fichier, lance pytest sous `coverage`
# (en mémoire, rien n'est écrit sur disque) et affiche une ligne de résultat.
_SCRIPT = """
import json, pathlib, sys
SOURCE = {source!r}
START = {start}
path = "/tmp/test_genere.py"
pathlib.Path(path).write_text(SOURCE, encoding="utf-8")
import coverage, pytest
cov = coverage.Coverage(data_file=None, include=[path])
cov.start()
code = pytest.main(["-q", "-p", "no:cacheprovider", "--rootdir=/tmp", path])
cov.stop()
percent = None
try:
    _, statements, _, missing, _ = cov.analysis2(path)
    statements = [n for n in statements if n >= START]
    if statements:
        missing = set(missing)
        percent = round(100 * sum(1 for n in statements if n not in missing) / len(statements), 1)
except Exception:
    percent = None
print()
print("{marker}" + json.dumps({{"coverage": percent}}))
sys.exit(int(code))
"""


@dataclass
class RunResult:
    """Même forme que agents.test_runner.RunResult (D) : le pipeline n'en lit que ces champs."""
    passed: bool
    output: str
    timed_out: bool = False
    coverage: Optional[float] = None


def build_script(tests: str, code: str) -> str:
    """Programme envoyé au bac à sable. Le code testé vient après les tests."""
    content = tests + "\n\n" + code + "\n"
    start_line = content[: len(tests) + 2].count("\n") + 1
    return _SCRIPT.format(source=content, start=start_line, marker=MARKER)


def parse_output(stdout: str) -> tuple:
    """Sépare la sortie lisible de la ligne de couverture (la dernière gagne). Renvoie (texte, couverture)."""
    found = _MARKER_LINE.findall(stdout)
    coverage = None
    if found:
        try:
            value = json.loads(found[-1]).get("coverage")
            if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 100:
                coverage = float(value)
        except ValueError:
            coverage = None
    return _MARKER_LINE.sub("", stdout).strip(), coverage


def sandbox_runner(tests: str, code: str, timeout_s: Optional[int] = None) -> RunResult:
    """Lance `tests` sur `code` dans le bac à sable. Lève AppError(SANDBOX_ERROR) si Docker est absent."""
    if has_unsafe_generated_code("generate_tests", {"tests": tests}):
        return RunResult(passed=False, output=REFUSED_MESSAGE)   # fail closed : rien n'est lancé
    settings = get_settings()
    result = run_code(build_script(tests, code), timeout_s or settings.max_exec_seconds)
    text, coverage = parse_output(result.stdout)
    output = mask_secrets(text + ("\n" + result.stderr if result.stderr else ""), settings).text
    if result.timed_out:
        return RunResult(passed=False, output="Délai dépassé", timed_out=True)
    return RunResult(passed=result.exit_code == 0, output=output[-OUTPUT_LIMIT_CHARS:], coverage=coverage)
