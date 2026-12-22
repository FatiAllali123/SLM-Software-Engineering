"""Mesure finale sur le jeu « test » (20 fonctions) : UNE seule fois par variante de prompt.

Protocole : PREREGISTRATION_AGENTS_V2.md, section « Mesure finale sur "test" ». Avant de lancer :
- le code et les prompts sont figés (commit poussé, CI verte) ; les empreintes sont vérifiées ici ;
- le modèle est le Run 1 en bf16, avec le contrôle 7/7 fait dans le notebook ;
- chaque variante tourne dans son propre notebook (une exécution dure plusieurs dizaines de minutes).
`evaluate_v2` refuse de relancer si le fichier de résultats existe. Un run qui plante AVANT d'écrire son fichier
n'a produit aucun résultat : il peut être relancé tel quel. Relancer malgré un fichier existant (force=True)
demande une justification écrite dans le rapport.

Usage : evaluate_final(llm, "standard")  puis, dans un autre notebook, evaluate_final(llm, "guided2")
"""
from collections.abc import Callable
from pathlib import Path

from .cost import GPU_PRICE_USD_PER_HOUR, cost_per_task, print_costs
from .eval_set_v2 import verify_eval_set
from .eval_stats import sign_test
from .evaluate_v2 import context_fingerprint, evaluate_v2, prompts_fingerprint
from .llm_protocol import LLMClient
from .test_runner import RunResult

MODES = ("single_agent", "multi_agent")
# Empreintes au moment du pré-enregistrement de la mesure finale
PINNED_PROMPTS = {"standard": "e2b99169406f", "guided2": "088fe81c0181"}
PINNED_CONTEXT = "b1780d0570f6"
Runner = Callable[[str, str], RunResult]


def pipeline_vs_skeleton(report: dict, mode: str, stage: str = "after") -> dict:
    """Génération + correction contre squelette + correction, par fonction (score de détection, test des signes)."""
    pairs = [(d[mode][stage]["mutation_score"], d["skeleton_repair"]["after"]["mutation_score"])
             for d in report["details"]]
    wins_pipeline = sum(a > b for a, b in pairs)
    wins_skeleton = sum(b > a for a, b in pairs)
    return {
        "mean_pipeline": round(sum(a for a, _ in pairs) / len(pairs), 3),
        "mean_skeleton": round(sum(b for _, b in pairs) / len(pairs), 3),
        "pipeline_better": wins_pipeline, "skeleton_better": wins_skeleton,
        "ties": len(pairs) - wins_pipeline - wins_skeleton, "sign_test_p": sign_test(wins_pipeline, wins_skeleton),
    }


def check_frozen(variant: str) -> None:
    if variant not in PINNED_PROMPTS:
        raise ValueError(f"Variante inconnue pour la mesure finale : {variant} (attendu : {', '.join(PINNED_PROMPTS)})")
    if prompts_fingerprint(variant) != PINNED_PROMPTS[variant]:
        raise RuntimeError(f"Les prompts « {variant} » ne sont plus ceux du pré-enregistrement "
                           f"({prompts_fingerprint(variant)} au lieu de {PINNED_PROMPTS[variant]}) : mesure refusée.")
    if context_fingerprint() != PINNED_CONTEXT:
        raise RuntimeError("Le code des réductions de contexte a changé depuis le pré-enregistrement : mesure refusée.")


def evaluate_final(
    llm: LLMClient | None, variant: str = "standard", output_dir: str = "app/docs/data",
    runner: Runner | None = None, price: float = GPU_PRICE_USD_PER_HOUR, allow_stub: bool = False,
) -> dict:
    check_frozen(variant)
    if llm is None and not allow_stub:
        raise ValueError("La mesure finale demande le vrai modèle (llm). allow_stub=True est réservé aux tests.")
    issues = verify_eval_set()
    if issues:
        raise RuntimeError(f"Le jeu v2 est invalide : {issues}")
    suffix = "" if variant == "standard" else f"_{variant}"
    output = Path(output_dir) / f"v2_test{suffix}.json"
    report = evaluate_v2(llm, split="test", output_path=str(output), runner=runner, prompt_variant=variant)

    costs = cost_per_task(report, price)
    print_costs(costs, price)
    comparisons = {mode: pipeline_vs_skeleton(report, mode) for mode in MODES}
    print("\nGénération + correction contre squelette + correction (score de détection par fonction)")
    for mode, c in comparisons.items():
        print(f"- {mode} : {c['mean_pipeline']} contre {c['mean_skeleton']} ; génération meilleure {c['pipeline_better']}, "
              f"squelette meilleur {c['skeleton_better']}, égalités {c['ties']}, test des signes p = {c['sign_test_p']}")
        if c["sign_test_p"] > 0.05:
            print("  → différence non démontrée (p > 0,05)")
    print("\nCe run est le résultat unique de cette variante sur « test » : ne pas le relancer.")
    return {"report": report, "costs": costs, "vs_skeleton": comparisons}


if __name__ == "__main__":
    raise SystemExit("Lancer evaluate_final(llm, 'standard') depuis un notebook avec le vrai modèle.")
