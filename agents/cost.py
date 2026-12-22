"""Coût et énergie estimés par tâche, avec la formule de A (benchmarking/notebooks/analyse-complementaire.ipynb).

    coût (USD)   = latence (s) / 3600 × tarif horaire du GPU
    énergie (Wh) = latence (s) / 3600 × puissance maximale du GPU   (un majorant, pas une mesure)

Le tarif de 0,35 USD/h est repris du notebook de A. Décision du groupe (A, 13 décembre 2026) : on le garde partout comme
**hypothèse non sourcée**. Kaggle est gratuit : le coût est une estimation, pas un coût facturé.
Le coût est proportionnel à la latence : changer le tarif change les montants, jamais les comparaisons.
La latence varie d'environ 7 % entre deux sessions pour un travail identique (mesuré par A sur le modèle de base) :
comparer les coûts seulement à l'intérieur d'une même session Kaggle.
Usage : python -m agents.cost app/docs/data/v2_test.json [tarif_usd_par_heure]
"""
import json
import sys
from pathlib import Path

GPU_PRICE_USD_PER_HOUR = 0.35
T4_MAX_POWER_W = 70
MODES = ("single_agent", "multi_agent")


def cost_usd(latency_s: float, price: float = GPU_PRICE_USD_PER_HOUR) -> float:
    return latency_s / 3600 * price


def energy_wh_max(latency_s: float, power_w: float = T4_MAX_POWER_W) -> float:
    return latency_s / 3600 * power_w


def _entry(latency_s: float, price: float, power_w: float) -> dict:
    return {"latency_s": round(latency_s, 2), "cost_usd": round(cost_usd(latency_s, price), 6),
            "energy_wh_max": round(energy_wh_max(latency_s, power_w), 4)}


def cost_per_task(report: dict, price: float = GPU_PRICE_USD_PER_HOUR, power_w: float = T4_MAX_POWER_W) -> dict:
    """Coût moyen par fonction : génération seule, et génération suivie de la correction si elle a été mesurée."""
    n = report["n_problems"]
    result = {}
    for mode in MODES:
        summary = report["summary"][mode]
        generation = summary["avg_latency_ms"] / 1000
        result[mode] = {"generation": _entry(generation, price, power_w)}
        if "repair_extra_latency_s" in summary:
            result[mode]["avec_correction"] = _entry(generation + summary["repair_extra_latency_s"] / n, price, power_w)
    if "skeleton_repair" in report["summary"]:
        result["skeleton_repair"] = {"avec_correction": _entry(
            report["summary"]["skeleton_repair"]["repair_extra_latency_s"] / n, price, power_w)}
    return result


def print_costs(costs: dict, price: float = GPU_PRICE_USD_PER_HOUR) -> None:
    print(f"\nCoût estimé par fonction (tarif {price} USD/h, hypothèse non sourcée ; énergie = majorant à {T4_MAX_POWER_W} W)")
    print("| Bras | Étape | Latence (s) | Coût (USD) | Énergie max (Wh) |")
    print("|---|---|---|---|---|")
    for arm, stages in costs.items():
        for stage, e in stages.items():
            print(f"| {arm} | {stage} | {e['latency_s']} | {e['cost_usd']} | {e['energy_wh_max']} |")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage : python -m agents.cost fichier.json [tarif_usd_par_heure]")
    tariff = float(sys.argv[2]) if len(sys.argv) > 2 else GPU_PRICE_USD_PER_HOUR
    print_costs(cost_per_task(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), tariff), tariff)
