"""Q4 : la boucle de débogage améliore-t-elle les tests générés ? (qualité, couverture, coût)

Part des tests déjà générés et enregistrés par evaluate_quality (app/docs/data/q3_quality.json),
donc sans régénérer : seuls les fichiers qui échouent coûtent un appel au modèle.
Un fichier est "valide" s'il passe sur le code correct ET échoue sur la version buggée :
supprimer des assertions pour faire passer un test ne peut donc pas améliorer le score.
"""
import json
from pathlib import Path

from .debugging import run_debugging
from .evaluate_quality import MODES, PROBLEMS, TIMEOUT_S, check_runner, check_tests
from .llm_protocol import LLMClient
from .prompts import PROMPT_VERSION
from .test_runner import run_pytest

SOURCE = "app/docs/data/q3_quality.json"
OUTPUT = "app/docs/data/q4_repair.json"


def _runner(tests_code: str, target_code: str):
    return run_pytest(tests_code, target_code, timeout_s=TIMEOUT_S)


def _coverage(tests_code: str, code: str) -> float:
    return run_pytest(tests_code, code, timeout_s=TIMEOUT_S, coverage=True).coverage or 0.0


def evaluate_repair(llm: LLMClient, source: str = SOURCE, output_path: str = OUTPUT, max_rounds: int = 2):
    check_runner()
    data = json.loads(Path(source).read_text(encoding="utf-8"))
    if data.get("stub"):
        raise ValueError("Le fichier source vient du stub : relancer evaluate_quality avec le vrai modèle.")

    details = []
    for problem, row in zip(PROBLEMS, data["details"], strict=True):
        print(f"Débogage de {problem['name']}...")
        entry = {"name": problem["name"]}
        for mode in MODES:
            before_tests = row[mode]["tests"]
            before = check_tests(before_tests, problem)
            debug = run_debugging(problem["code"], before_tests, llm, _runner, max_rounds)
            outcome = json.loads(debug.result)
            after = check_tests(outcome["tests"], problem)
            entry[mode] = {
                "before": {**before, "coverage": _coverage(before_tests, problem["code"])},
                "after": {**after, "coverage": _coverage(outcome["tests"], problem["code"])},
                "status": outcome["status"], "rounds": outcome["rounds"], "tests": outcome["tests"],
                "history": outcome["history"],
                "extra_input_tokens": debug.tokens_in, "extra_output_tokens": debug.tokens_out,
                "extra_latency_ms": int(debug.latency_s * 1000),
            }
        details.append(entry)

    n = len(details)
    summary = {}
    for mode in MODES:
        rows = [d[mode] for d in details]
        summary[mode] = {
            "valid_before": sum(r["before"]["valid"] for r in rows),
            "valid_after": sum(r["after"]["valid"] for r in rows),
            "passing_before": sum(r["before"]["passes_correct"] for r in rows),
            "passing_after": sum(r["after"]["passes_correct"] for r in rows),
            "repaired": sum(r["status"] == "fixed" for r in rows),
            "avg_coverage_before": round(sum(r["before"]["coverage"] for r in rows) / n, 1),
            "avg_coverage_after": round(sum(r["after"]["coverage"] for r in rows) / n, 1),
            "extra_llm_calls": sum(r["rounds"] for r in rows),
            "extra_input_tokens": sum(r["extra_input_tokens"] for r in rows),
            "extra_output_tokens": sum(r["extra_output_tokens"] for r in rows),
            "extra_latency_ms": sum(r["extra_latency_ms"] for r in rows),
        }

    print(f"\n| Mode | Valides avant → après | Passent sur le code correct avant → après | Couverture moyenne (%) "
          f"| Appels en plus | Tokens en plus (entrée / sortie) | Temps en plus (s) |   (sur {n} fonctions)")
    print("|---|---|---|---|---|---|---|")
    for mode, s in summary.items():
        print(f"| {mode} | {s['valid_before']} → {s['valid_after']} | {s['passing_before']} → {s['passing_after']} "
              f"| {s['avg_coverage_before']} → {s['avg_coverage_after']} | {s['extra_llm_calls']} "
              f"| {s['extra_input_tokens']} / {s['extra_output_tokens']} | {s['extra_latency_ms'] / 1000:.1f} |")

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    report = {"prompt_version": PROMPT_VERSION, "max_rounds": max_rounds, "summary": summary, "details": details}
    Path(output_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n✅ Détails sauvegardés dans {output_path}")
    return summary
