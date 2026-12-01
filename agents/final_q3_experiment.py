import json
import os
import statistics
import time

from .llm_client_stub import LLMClientStub
from .llm_protocol import LLMClient
from .pipeline import run_pipeline


def generate_final_table(llm: LLMClient = None):
    """Génère le tableau final de la Q3 avec le client fourni (stub ou vrai modèle)."""
    print("🚀 Génération du tableau final pour la Q3...\n")
    
    # Si aucun client n'est fourni, on utilise le stub par défaut
    if llm is None:
        llm = LLMClientStub()
        print("⚠️ Utilisation du Stub (les chiffres sont simulés).")
    
    # 1. Charger le dataset
    dataset_path = os.path.join(os.path.dirname(__file__), "q3_dataset.json")
    with open(dataset_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    tasks = data["tasks"]
    
    # 2. Listes pour les statistiques
    single_times, single_in, single_out = [], [], []
    multi_times, multi_in, multi_out = [], [], []
    
    # 3. Lancer les deux modes
    for task in tasks:
        try:
            # Mode Single
            start = time.time()
            res_single = run_pipeline(task="analyze", code=task["code"], language="python", mode="single_agent", llm=llm)
            single_times.append(time.time() - start)
            single_in.append(res_single["metrics"]["input_tokens"])
            single_out.append(res_single["metrics"]["output_tokens"])
            
            # Mode Multi
            start = time.time()
            res_multi = run_pipeline(task="analyze", code=task["code"], language="python", mode="multi_agent", llm=llm)
            multi_times.append(time.time() - start)
            multi_in.append(res_multi["metrics"]["input_tokens"])
            multi_out.append(res_multi["metrics"]["output_tokens"])
            
        except Exception as e:
            print(f"⚠️ Erreur sur {task['id']} : {e}")
    
    # 4. Calculer les moyennes
    avg_single_time = statistics.mean(single_times) if single_times else 0
    avg_multi_time = statistics.mean(multi_times) if multi_times else 0
    avg_single_in = statistics.mean(single_in) if single_in else 0
    avg_multi_in = statistics.mean(multi_in) if multi_in else 0
    avg_single_out = statistics.mean(single_out) if single_out else 0
    avg_multi_out = statistics.mean(multi_out) if multi_out else 0
    
    # 5. Afficher le tableau Markdown
    print("\n" + "="*80)
    print("📊 TABLEAU FINAL POUR LE RAPPORT (Q3)")
    print("="*80)
    print("\n| Métrique | Single-Agent | Multi-Agent | Surcoût |")
    print("|---|---|---|---|")
    print(f"| Temps moyen (s) | {avg_single_time:.4f} | {avg_multi_time:.4f} | +{(avg_multi_time/avg_single_time - 1)*100:.1f} % |")
    print(f"| Tokens d'entrée moyens | {avg_single_in:.1f} | {avg_multi_in:.1f} | +{(avg_multi_in/avg_single_in - 1)*100:.1f} % |")
    print(f"| Tokens de sortie moyens | {avg_single_out:.1f} | {avg_multi_out:.1f} | +{(avg_multi_out/avg_single_out - 1)*100:.1f} % |")
    print("\n" + "="*80)
    
    # 6. Sauvegarder en JSON
    os.makedirs("results", exist_ok=True)
    output = {
        "single_agent": {"avg_time": avg_single_time, "avg_in": avg_single_in, "avg_out": avg_single_out},
        "multi_agent": {"avg_time": avg_multi_time, "avg_in": avg_multi_in, "avg_out": avg_multi_out}
    }
    with open("results/final_q3_table.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=4)
    print("✅ Tableau sauvegardé dans results/final_q3_table.json")

if __name__ == "__main__":
    generate_final_table() # Lance avec le stub par défaut