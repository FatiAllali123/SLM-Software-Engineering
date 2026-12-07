"""Expérience Q3 : comparaison Single-Agent vs Multi-Agent.

Génère un tableau Markdown avec les moyennes sur les tâches valides,
et affiche les erreurs à part.
"""
import json
import os
import time
import statistics

from .pipeline import run_pipeline
from .llm_client_stub import LLMClientStub
from .llm_protocol import LLMClient


def generate_final_table(llm: LLMClient = None):
    """Génère le tableau final de la Q3 avec le client fourni (stub ou vrai modèle)."""
    print("🚀 Génération du tableau final pour la Q3...\n")
    
    if llm is None:
        llm = LLMClientStub()
        print("⚠️ Utilisation du Stub (les chiffres sont simulés).")
    
    # 1. Charger le dataset
    dataset_path = os.path.join(os.path.dirname(__file__), "q3_dataset.json")
    with open(dataset_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    tasks = data["tasks"]
    
    # 2. Listes pour les statistiques (tâches valides uniquement)
    single_times, single_in, single_out = [], [], []
    multi_times, multi_in, multi_out = [], [], []
    errors = []  # Tâches en erreur (exclues des moyennes)
    
    # 3. Lancer les deux modes
    for task in tasks:
        try:
            # Mode Single
            start = time.time()
            res_single = run_pipeline(task="analyze", code=task["code"], language="python", mode="single_agent", llm=llm)
            time_single = time.time() - start
            single_times.append(time_single)
            single_in.append(res_single["metrics"]["input_tokens"])
            single_out.append(res_single["metrics"]["output_tokens"])
            
            # Mode Multi
            start = time.time()
            res_multi = run_pipeline(task="analyze", code=task["code"], language="python", mode="multi_agent", llm=llm)
            time_multi = time.time() - start
            multi_times.append(time_multi)
            multi_in.append(res_multi["metrics"]["input_tokens"])
            multi_out.append(res_multi["metrics"]["output_tokens"])
            
        except Exception as e:
            # Tâche en erreur : on l'ajoute à la liste des erreurs, pas aux moyennes
            errors.append({"task_id": task["id"], "error": str(e)})
            print(f"⚠️ Erreur sur {task['id']} (exclue des moyennes) : {e}")
    
    # 4. Calculer les moyennes (uniquement sur les tâches valides)
    avg_single_time = statistics.mean(single_times) if single_times else 0
    avg_multi_time = statistics.mean(multi_times) if multi_times else 0
    avg_single_in = statistics.mean(single_in) if single_in else 0
    avg_multi_in = statistics.mean(multi_in) if multi_in else 0
    avg_single_out = statistics.mean(single_out) if single_out else 0
    avg_multi_out = statistics.mean(multi_out) if multi_out else 0
    
    # 5. Afficher le tableau Markdown
    print("\n" + "="*80)
    print(f"📊 TABLEAU FINAL POUR LE RAPPORT (Q3) - {len(single_times)} tâches valides")
    print("="*80)
    print("\n| Métrique | Single-Agent | Multi-Agent | Surcoût |")
    print("|---|---|---|---|")
    print(f"| Temps moyen (s) | {avg_single_time:.4f} | {avg_multi_time:.4f} | +{(avg_multi_time/avg_single_time - 1)*100:.1f} % |")
    print(f"| Tokens d'entrée moyens | {avg_single_in:.1f} | {avg_multi_in:.1f} | +{(avg_multi_in/avg_single_in - 1)*100:.1f} % |")
    print(f"| Tokens de sortie moyens | {avg_single_out:.1f} | {avg_multi_out:.1f} | +{(avg_multi_out/avg_single_out - 1)*100:.1f} % |")
    print("\n" + "="*80)
    
    # 6. Afficher les erreurs à part (si des tâches ont échoué)
    if errors:
        print(f"\n⚠️ Tâches en erreur (exclues des moyennes) : {len(errors)}")
        for err in errors:
            print(f"   - {err['task_id']} : {err['error']}")
    
    # 7. Sauvegarder en JSON
    os.makedirs("results", exist_ok=True)
    output = {
        "tasks_valid": len(single_times),
        "tasks_errors": len(errors),
        "single_agent": {"avg_time": avg_single_time, "avg_in": avg_single_in, "avg_out": avg_single_out},
        "multi_agent": {"avg_time": avg_multi_time, "avg_in": avg_multi_in, "avg_out": avg_multi_out},
        "errors": errors
    }
    with open("results/final_q3_table.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=4)
    print(f"\n✅ Tableau sauvegardé dans results/final_q3_table.json")


if __name__ == "__main__":
    generate_final_table()  # Lance avec le stub par défaut