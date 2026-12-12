"""Ablation « contexte complet contre réduit » sur la génération de tests (jeu v2, split « dev »).

Question : montrer au modèle moins de code fait-il économiser des tokens sans dégrader les tests ?
Trois contextes, mêmes prompts « standard », même modèle, génération seule (pas de boucle de correction,
qui verrait le code complet et masquerait l'effet) :
- "full"        : le code complet (référence, celui de toutes les mesures précédentes) ;
- "reduced"     : signatures seules, sans docstring (`reduce_context`, gelé) ;
- "reduced_doc" : signatures et docstrings, sans le corps (bras exploratoire).
L'analyse statique voit toujours le code complet. Protocole et hypothèses : PREREGISTRATION_AGENTS_V2.md,
section « Ablation du contexte ». Lancer UNE fois par jeu de réglage : le résultat ne sert pas à retoucher `reduce_context`.

Usage : evaluate_ablation(llm)  (écrit app/docs/data/v2_dev_ctx_<contexte>.json, un fichier par contexte)
"""
import json
from collections.abc import Callable
from pathlib import Path

from .compare_runs import compare_reports
from .evaluate_v2 import evaluate_v2
from .llm_protocol import LLMClient
from .pipeline import CONTEXT_MODES
from .test_runner import RunResult

MODES = ("single_agent", "multi_agent")
REFERENCE_PATH = "app/docs/data/v2_dev.json"
Runner = Callable[[str, str], RunResult]


def check_against_reference(full_report: dict, reference_path: str = REFERENCE_PATH) -> str:
    """Le bras « full » doit redonner la génération du run « standard » déjà dans le dépôt (décodage déterministe)."""
    path = Path(reference_path)
    if not path.exists():
        return f"Contrôle non fait : {reference_path} est absent."
    reference = json.loads(path.read_text(encoding="utf-8"))
    if reference.get("prompts_sha256") != full_report.get("prompts_sha256") or reference["split"] != full_report["split"]:
        return "Contrôle non fait : le run de référence n'a pas les mêmes prompts ou le même jeu."
    for mode in MODES:
        old = reference["summary"][mode]["before"]
        new = full_report["summary"][mode]["before"]
        if (old["passes_correct"], old["mean_mutation_score"]) != (new["passes_correct"], new["mean_mutation_score"]):
            return (f"⚠️ Le bras « full » ne reproduit pas {reference_path} ({mode} : "
                    f"{old['passes_correct']} → {new['passes_correct']} passent, score {old['mean_mutation_score']} "
                    f"→ {new['mean_mutation_score']}) : ne pas interpréter l'ablation avant d'avoir compris pourquoi.")
    return f"✅ Le bras « full » reproduit la génération de {reference_path} (mêmes scores)."


def evaluate_ablation(
    llm: LLMClient | None = None, split: str = "dev", contexts: tuple[str, ...] = CONTEXT_MODES,
    output_dir: str = "app/docs/data", runner: Runner | None = None, reference_path: str = REFERENCE_PATH,
) -> dict:
    if "full" not in contexts:
        raise ValueError("Le contexte « full » est la référence : il doit faire partie de l'ablation.")
    reports = {}
    for context in contexts:
        print(f"\n===== Contexte « {context} » =====")
        output = Path(output_dir) / f"v2_{split}_ctx_{context}.json"
        reports[context] = evaluate_v2(llm, split=split, repair_rounds=0, output_path=str(output), runner=runner,
                                       context_mode=context)
    comparisons = {c: compare_reports(reports["full"], reports[c]) for c in contexts if c != "full"}
    control = check_against_reference(reports["full"], reference_path)
    _print_summary(reports, comparisons, control)
    return {"reports": reports, "comparisons": comparisons, "control": control}


def _print_summary(reports: dict, comparisons: dict, control: str) -> None:
    n = next(iter(reports.values()))["n_problems"]
    print(f"\n| Contexte | Mode | Passe sur le code correct | Détecte les 3 bugs | Score de détection moyen "
          f"| Tokens in (moyenne) | Écart vs full | Tokens out | Latence (ms) |   (sur {n} fonctions)")
    print("|---|---|---|---|---|---|---|---|---|")
    for context, report in reports.items():
        for mode in MODES:
            s = report["summary"][mode]
            base = reports["full"]["summary"][mode]["avg_input_tokens"]
            gap = "-" if context == "full" or not base else f"{(s['avg_input_tokens'] / base - 1) * 100:+.1f} %"
            before = s["before"]
            print(f"| {context} | {mode} | {before['passes_correct']}/{before['n']} | {before['valid']}/{before['n']} "
                  f"| {before['mean_mutation_score']:.2f} | {s['avg_input_tokens']} | {gap} "
                  f"| {s['avg_output_tokens']} | {s['avg_latency_ms']} |")
    for context, comparison in comparisons.items():
        print(f"\n« {context} » contre « full » (score de détection par fonction, génération seule)")
        for mode in MODES:
            r = comparison[mode]
            print(f"- {mode} : score moyen {r['mean_score_a']} → {r['mean_score_b']} ; "
                  f"{context} meilleur {r['b_better']}, full meilleur {r['a_better']}, égalités {r['ties']}, "
                  f"test des signes p = {r['sign_test_p']} ; tokens d'entrée {r['avg_input_tokens_a']} → "
                  f"{r['avg_input_tokens_b']}")
            if r["sign_test_p"] > 0.05:
                print("  → différence non démontrée (p > 0,05)")
    print(f"\n{control}")


if __name__ == "__main__":
    evaluate_ablation()
