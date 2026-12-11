"""Évaluation de la qualité des tests générés (Q3).

Un fichier de tests est "valide" seulement s'il PASSE sur le code correct
et ÉCHOUE sur une version volontairement buggée de ce code.

Les tests sont lancés par pytest dans un sous-processus avec un délai maximum,
un dossier temporaire et un environnement sans variables secrètes.
Ce n'est PAS un bac à sable complet (réseau et disque restent accessibles) :
à lancer sur une machine jetable (Kaggle), pas sur ton PC avec un vrai modèle.
"""
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from .llm_client_stub import LLMClientStub
from .llm_protocol import LLMClient
from .pipeline import run_pipeline
from .prompts import PROMPT_VERSION
from .test_generation import PytestSkeletonGenerator

TIMEOUT_S = 20
MODES = ("single_agent", "multi_agent")
SECRET_NAMES = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL", re.IGNORECASE)


def _problem(name: str, args: str, body: str, bug: str) -> dict:
    header = f"def {name}({args}):\n    "
    return {"name": name, "code": header + body, "bug": header + bug}


# Jeu fixe de 10 problèmes : (nom, arguments, code correct, code buggé)
PROBLEMS = [
    _problem("addition", "a, b", "return a + b", "return a - b"),
    _problem("factorielle", "n", "if n <= 1:\n        return 1\n    return n * factorielle(n - 1)",
             "if n <= 1:\n        return 1\n    return n + factorielle(n - 1)"),
    _problem("est_pair", "n", "return n % 2 == 0", "return n % 2 == 1"),
    _problem("maximum", "lst", "return max(lst) if lst else None", "return min(lst) if lst else None"),
    _problem("compte_voyelles", "s", "return sum(1 for c in s.lower() if c in 'aeiouy')",
             "return sum(1 for c in s.lower() if c not in 'aeiouy')"),
    _problem("inverse_chaine", "s", "return s[::-1]", "return s"),
    _problem("somme_liste", "lst", "return sum(lst)", "return sum(lst[1:])"),
    _problem("est_palindrome", "s", "return s == s[::-1]", "return True"),
    _problem("compte_mots", "phrase", "return len(phrase.split())", "return len(phrase)"),
    _problem("moyenne", "lst", "return sum(lst) / len(lst) if lst else 0",
             "return sum(lst) / (len(lst) + 1) if lst else 0"),
]


def _pytest(tests_code: str, target_code: str) -> subprocess.CompletedProcess | None:
    """Lance pytest sur les tests + le code visé. None si le délai est dépassé."""
    # Le code testé est placé APRÈS les tests : il remplace toute copie écrite par le modèle
    content = tests_code + "\n\n" + target_code + "\n"
    # On garde l'environnement (Windows en a besoin pour trouver pytest), sans les secrets
    env = {k: v for k, v in os.environ.items() if not SECRET_NAMES.search(k)}
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "test_genere.py").write_text(content, encoding="utf-8")
        try:
            return subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_genere.py"],
                cwd=folder, env=env, capture_output=True, timeout=TIMEOUT_S, check=False,
            )
        except subprocess.TimeoutExpired:
            return None


def _run_pytest(tests_code: str, target_code: str) -> bool:
    """True si tous les tests passent avec target_code."""
    done = _pytest(tests_code, target_code)
    return done is not None and done.returncode == 0  # 0 = au moins un test, et tous passent


def check_runner() -> None:
    """Arrête tout si pytest ne marche pas, au lieu d'afficher des zéros trompeurs."""
    done = _pytest("def test_ok():\n    assert True", "")
    if done is None or done.returncode != 0:
        detail = "délai dépassé" if done is None else (done.stdout + done.stderr).decode(errors="replace")
        raise RuntimeError(f"pytest ne fonctionne pas dans le sous-processus : {detail}")


def check_tests(tests_code: str, problem: dict) -> dict:
    passes = _run_pytest(tests_code, problem["code"])
    detects = passes and not _run_pytest(tests_code, problem["bug"])
    return {"passes_correct": passes, "valid": detects}


def _skeleton(code: str) -> str:
    generator = PytestSkeletonGenerator()
    generator.visit(ast.parse(code))
    return generator.test_code


class _Recorder:
    """Garde les réponses brutes du modèle pour pouvoir les relire."""

    def __init__(self, llm):
        self.llm, self.outputs = llm, []

    def generate(self, prompt, max_new_tokens=512, temperature=0.0):
        response = self.llm.generate(prompt, max_new_tokens=max_new_tokens, temperature=temperature)
        self.outputs.append(response.text)
        return response


def evaluate_quality(llm: LLMClient = None, output_path: str = "app/docs/data/q3_quality.json"):
    """Compare squelette seul, single-agent et multi-agent."""
    check_runner()
    stub = llm is None
    if stub:
        llm = LLMClientStub()
        print("⚠️ Utilisation du Stub (les chiffres sont simulés).")
        output_path = "results/q3_quality_stub.json"

    details = []
    for problem in PROBLEMS:
        print(f"Traitement de {problem['name']}...")
        skeleton = _skeleton(problem["code"])
        entry = {"name": problem["name"], "skeleton": check_tests(skeleton, problem)}
        for mode in MODES:
            recorder = _Recorder(llm)
            res = run_pipeline("generate_tests", problem["code"], "python", mode, recorder)
            tests = res["result"]["tests"]
            entry[mode] = {
                **check_tests(tests, problem),
                "from_model": tests != skeleton,  # False = réponse illisible, squelette gardé
                "tests": tests,
                "raw_outputs": recorder.outputs,
                **res["metrics"],
            }
        details.append(entry)

    n = len(details)
    summary = {}
    for mode in ("skeleton", *MODES):
        rows = [d[mode] for d in details]
        summary[mode] = {key: sum(r[key] for r in rows) for key in ("passes_correct", "valid")}
        if mode != "skeleton":
            summary[mode]["from_model"] = sum(r["from_model"] for r in rows)
            for key in ("llm_calls", "input_tokens", "output_tokens", "latency_ms"):
                summary[mode][f"avg_{key}"] = round(sum(r[key] for r in rows) / n, 1)

    print(f"\n| Mode | Passe sur le code correct | Valide (détecte aussi le bug) | Écrit par le modèle "
          f"| Appels | Tokens in | Tokens out | Latence (ms) |   (sur {n} problèmes)")
    print("|---|---|---|---|---|---|---|---|")
    for mode, s in summary.items():
        extra = [s.get(k, "-") for k in
                 ("from_model", "avg_llm_calls", "avg_input_tokens", "avg_output_tokens", "avg_latency_ms")]
        print(f"| {mode} | {s['passes_correct']} | {s['valid']} | " + " | ".join(map(str, extra)) + " |")

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    report = {"prompt_version": PROMPT_VERSION, "stub": stub, "summary": summary, "details": details}
    Path(output_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n✅ Détails (tests et réponses brutes) sauvegardés dans {output_path}")
    return summary


if __name__ == "__main__":
    evaluate_quality()
