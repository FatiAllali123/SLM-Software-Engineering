"""Analyse des tests déjà générés (aucun appel au modèle) : couverture et taux d'erreur.

Lit un rapport de la mesure (par exemple ``app/docs/data/v2_test.json``), rejoue chaque fichier de tests sur
le code CORRECT de la fonction, et mesure :
  - le taux de fichiers de tests qui échouent sur le code correct, avec la cause de l'échec ;
  - la couverture de lignes du code testé (même outil de mesure que ``test_runner``), sur les fichiers qui passent.

Ce que mesure « contredit la référence » : un test qui affirme quelque chose de faux sur le code correct
(valeur attendue fausse) ou qui cite un nom qui n'existe pas. C'est un indicateur proche du taux d'hallucination,
pas une mesure de l'hallucination du modèle en général : il ne vaut que pour la génération de tests.

Ce fichier n'est pas surveillé par provenance.py : il ne change ni le code mesuré ni ses résultats.

Usage :  python -m agents.results_analysis app/docs/data/v2_test.json [sortie.json]
"""
import json
import re
import sys
from pathlib import Path

from .eval_set_v2 import problems_for
from .evaluate_quality import _skeleton
from .test_runner import run_pytest

MODES = ("skeleton", "single_agent", "multi_agent", "skeleton_repair")
STAGES = ("avant correction", "après correction")
# « skeleton » avant correction et « skeleton_repair » après correction décrivent le même bras de contrôle.
COMBINATIONS = {("skeleton", "avant correction"), ("single_agent", "avant correction"),
                ("single_agent", "après correction"), ("multi_agent", "avant correction"),
                ("multi_agent", "après correction"), ("skeleton_repair", "après correction")}
CAUSES = ("passe", "valeur attendue fausse", "exception ou nom inconnu", "erreur de syntaxe", "aucun test", "délai",
          "autre")
CONTRADICTION = ("valeur attendue fausse", "exception ou nom inconnu")  # tests qui contredisent le code correct
_EXCEPTIONS = re.compile(r"\b(NameError|AttributeError|TypeError|ImportError|ModuleNotFoundError|KeyError|"
                         r"IndexError|ValueError|ZeroDivisionError|RecursionError)\b")


def classify(passed: bool, output: str, timed_out: bool) -> str:
    """Cause de l'échec d'un fichier de tests lancé sur le code correct."""
    if passed:
        return "passe"
    if timed_out:
        return "délai"
    if "SyntaxError" in output or "IndentationError" in output:
        return "erreur de syntaxe"
    if "no tests ran" in output or "collected 0 items" in output:
        return "aucun test"
    if "AssertionError" in output or re.search(r"^E\s+assert ", output, re.MULTILINE):
        return "valeur attendue fausse"
    if _EXCEPTIONS.search(output):
        return "exception ou nom inconnu"
    return "autre"


def _tests_for(entry: dict, mode: str, stage: str, code: str) -> str:
    if stage == "après correction":
        return entry[mode]["repaired_tests"]
    return _skeleton(code) if mode in ("skeleton", "skeleton_repair") else entry[mode]["tests"]


def analyse(report_path: str, output_path: str | None = None) -> dict:
    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    problems = {p["name"]: p for p in problems_for(report["split"])}
    rows: dict = {}
    for entry in report["details"]:
        code = problems[entry["name"]]["code"]
        for mode in MODES:
            if mode not in entry:
                continue
            for stage in STAGES:
                if (mode, stage) not in COMBINATIONS:
                    continue
                done = run_pytest(_tests_for(entry, mode, stage, code), code, coverage=True)
                cause = classify(done.passed, done.output, done.timed_out)
                rows.setdefault((mode, stage), []).append(
                    {"name": entry["name"], "cause": cause, "coverage": done.coverage})
    summary = {}
    for (mode, stage), items in rows.items():
        n = len(items)
        causes = {c: sum(i["cause"] == c for i in items) for c in CAUSES}
        covered = [i["coverage"] for i in items if i["cause"] == "passe" and i["coverage"] is not None]
        # Le squelette n'est pas écrit par le modèle : il appelle les fonctions avec des 0. Ses échecs ne contredisent
        # pas la référence, ils montrent seulement que le squelette est un point de départ à compléter.
        written_by_model = (mode, stage) != ("skeleton", "avant correction")
        contradicts = sum(causes[c] for c in CONTRADICTION) if written_by_model else None
        summary[f"{mode} / {stage}"] = {
            "n": n,
            "passent_sur_code_correct": causes["passe"],
            "taux_echec_sur_code_correct": round(100 * (n - causes["passe"]) / n, 1),
            "contredisent_la_reference": contradicts,
            "taux_contradiction": round(100 * contradicts / n, 1) if written_by_model else None,
            "causes": {c: v for c, v in causes.items() if v},
            "couverture_moyenne_des_fichiers_qui_passent": round(sum(covered) / len(covered), 1) if covered else None,
            "n_couverture": len(covered),
        }
    result = {"source": report_path, "split": report["split"], "prompt_variant": report.get("prompt_variant"),
              "git_commit_du_rapport": report.get("git_commit"), "summary": summary,
              "details": {f"{m} / {s}": items for (m, s), items in rows.items()}}
    if output_path:
        Path(output_path).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def print_table(result: dict) -> None:
    print(f"Source : {result['source']}  (variante {result['prompt_variant']}, {result['split']})\n")
    print("| Mode / étape | n | Passent | Échec (%) | Contredisent la référence | Couverture moyenne (%) | Causes |")
    print("|---|---|---|---|---|---|---|")
    for name, s in result["summary"].items():
        causes = ", ".join(f"{c} : {v}" for c, v in s["causes"].items() if c != "passe") or "-"
        print(f"| {name} | {s['n']} | {s['passent_sur_code_correct']} | {s['taux_echec_sur_code_correct']} | "
              f"{'sans objet' if s['contredisent_la_reference'] is None else str(s['contredisent_la_reference']) + ' (' + str(s['taux_contradiction']) + ' %)'} | "
              f"{s['couverture_moyenne_des_fichiers_qui_passent']} (sur {s['n_couverture']}) | {causes} |")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    out = sys.argv[2] if len(sys.argv) > 2 else None
    print_table(analyse(sys.argv[1], out))
