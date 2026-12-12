"""Compare deux exécutions de evaluate_v2 sur les mêmes fonctions (ex. prompt standard contre prompt guided).

Comparaison par paires sur le score de détection (combien de bugs le test attrape), avec le test des signes.
Usage : python -m agents.compare_runs app/docs/data/v2_dev.json app/docs/data/v2_dev_guided.json
"""
import json
import sys
from pathlib import Path

from .eval_stats import sign_test

MODES = ("single_agent", "multi_agent")


def label(report: dict) -> str:
    """Nom court d'une exécution : variante de prompt, plus le contexte s'il n'est pas « full »."""
    variant = report.get("prompt_variant", "standard")
    context = report.get("context_mode", "full")
    return variant if context == "full" else f"{variant}, contexte {context}"


def compare_runs(path_a: str, path_b: str, stage: str = "before") -> dict:
    """Compare B à A. `stage` : "before" (génération seule) ou "after" (après correction)."""
    a = json.loads(Path(path_a).read_text(encoding="utf-8"))
    b = json.loads(Path(path_b).read_text(encoding="utf-8"))
    return compare_reports(a, b, stage)


def compare_reports(a: dict, b: dict, stage: str = "before") -> dict:
    """Même comparaison, à partir de deux rapports déjà chargés (sortie de evaluate_v2)."""
    if a["split"] != b["split"]:
        raise ValueError(f"Les deux exécutions ne portent pas sur le même jeu : {a['split']} et {b['split']}")
    names_a = [d["name"] for d in a["details"]]
    if names_a != [d["name"] for d in b["details"]]:
        raise ValueError("Les deux exécutions ne portent pas sur les mêmes fonctions.")
    result = {"a": label(a), "b": label(b), "split": a["split"], "n": len(names_a), "stage": stage}
    for mode in MODES:
        rows_a = [d[mode][stage] for d in a["details"]]
        rows_b = [d[mode][stage] for d in b["details"]]
        better_a = sum(x["mutation_score"] > y["mutation_score"] for x, y in zip(rows_a, rows_b, strict=True))
        better_b = sum(y["mutation_score"] > x["mutation_score"] for x, y in zip(rows_a, rows_b, strict=True))
        result[mode] = {
            "mean_score_a": round(sum(r["mutation_score"] for r in rows_a) / len(rows_a), 3),
            "mean_score_b": round(sum(r["mutation_score"] for r in rows_b) / len(rows_b), 3),
            "passes_correct_a": sum(r["passes_correct"] for r in rows_a),
            "passes_correct_b": sum(r["passes_correct"] for r in rows_b),
            "avg_input_tokens_a": _average([d[mode].get("input_tokens", 0) for d in a["details"]]),
            "avg_input_tokens_b": _average([d[mode].get("input_tokens", 0) for d in b["details"]]),
            "a_better": better_a, "b_better": better_b, "ties": len(rows_a) - better_a - better_b,
            "sign_test_p": sign_test(better_a, better_b),
        }
    return result


def _average(values: list[float]) -> float:
    return round(sum(values) / len(values), 1) if values else 0.0


def _print(result: dict) -> None:
    print(f"{result['b']} contre {result['a']} sur « {result['split']} » ({result['n']} fonctions, {result['stage']})")
    for mode in MODES:
        r = result[mode]
        print(f"- {mode} : score moyen {r['mean_score_a']} → {r['mean_score_b']} ; "
              f"passent sur le code correct {r['passes_correct_a']} → {r['passes_correct_b']} ; "
              f"{result['b']} meilleur {r['b_better']}, {result['a']} meilleur {r['a_better']}, "
              f"égalités {r['ties']}, test des signes p = {r['sign_test_p']} ; "
              f"tokens d'entrée moyens {r['avg_input_tokens_a']} → {r['avg_input_tokens_b']}")
        if r["sign_test_p"] > 0.05:
            print("  → différence non démontrée (p > 0,05)")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit("Usage : python -m agents.compare_runs fichier_A.json fichier_B.json [before|after]")
    _print(compare_runs(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "before"))
