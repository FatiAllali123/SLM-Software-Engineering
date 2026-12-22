# Run1 – Intégration et évaluation du modèle fine-tuné Qwen2.5-Coder-1.5B

## 1. Objectif

Cette étape consiste à intégrer le modèle fine-tuné Run1 dans la plateforme Software Engineering Assistant et à vérifier son fonctionnement à travers une série de tests de génération de code.

Le modèle utilisé est `Qwen/Qwen2.5-Coder-1.5B-Instruct`, spécialisé à l'aide d'un adaptateur LoRA issu du fine-tuning Run1.

## 2. Intégration technique

Les modifications réalisées concernent :

- `llm/backends/qwen_run1.py` : implémentation du backend Run1.
- `models/factory.py` : ajout de la configuration `qwen_run1`.
- `llm/backends/__init__.py` : prise en charge du chargement du backend.

### Configuration du modèle

| Paramètre | Valeur |
|---|---|
| Modèle de base | Qwen2.5-Coder-1.5B-Instruct |
| Fine-tuning | Run1 – LoRA |
| Adaptateur | LoRA fusionné avec le modèle |
| Précision | BF16 |
| GPU de test | NVIDIA Tesla T4 |
| Génération | Déterministe (`do_sample=False`) |
| Max new tokens | 512 |

Le backend charge le modèle de base, applique l'adaptateur LoRA, puis fusionne les poids avec `merge_and_unload()`.

Le modèle est accessible à travers `RealLLMClient` avec le nom `qwen_run1`.

## 3. Tests de génération

Une comparaison a été réalisée entre les résultats de référence Run1 et les résultats obtenus avec le backend intégré.

**Nombre de tâches testées : 15 (P1 à P15).**

Pour chaque tâche, les mesures collectées sont :

- Latence de génération.
- Nombre de tokens en entrée.
- Nombre de tokens en sortie.
- Vitesse de génération en tokens/seconde.
- Réponse générée par le modèle intégré.

Les résultats détaillés sont disponibles dans :

`run1_integration_comparison.csv`

### Résultats moyens

| Métrique | Référence | Intégration Run1 |
|---|---:|---:|
| Latence moyenne | 5,91 s | 7,18 s |
| Vitesse moyenne | 25,21 tokens/s | 20,76 tokens/s |

Les valeurs de référence proviennent des fichiers d'évaluation Run1. Les valeurs d'intégration proviennent des tests effectués avec `RealLLMClient`.

### Observations

- Les 15 générations ont été exécutées sans erreur technique.
- Les réponses obtenues pour P1 et P2 sont identiques aux réponses de référence.
- Les performances de génération de l'intégration sont inférieures à celles de référence.
- Les conditions d'exécution n'ayant pas été contrôlées de manière strictement identique, cet écart ne permet pas à lui seul de conclure à une différence de qualité du modèle.

## 4. Fichiers de référence utilisés

Les fichiers suivants ont été utilisés pour récupérer les résultats de l'évaluation initiale :

- `benchmark_...csv` : mesures de génération et résultats des tâches.
- `energie_...csv` : mesures énergétiques.
- `humaneval_...json` : résultats HumanEval.
- `passk_...json` : résultats Pass@k.
- `vulnerabilites_...csv` : résultats de détection des vulnérabilités.
- `run_meta_...json` : métadonnées de l'évaluation.

## 5. État d'avancement

### Réalisé

- [x] Création du backend Run1.
- [x] Intégration dans la factory.
- [x] Chargement du modèle fine-tuné avec l'adaptateur LoRA.
- [x] Vérification de la précision BF16.
- [x] Test de génération via `RealLLMClient`.
- [x] Exécution des 15 tâches P1 à P15.
- [x] Collecte des métriques de génération.
- [x] Comparaison des performances moyennes avec la référence.



## 6. Conclusion

L'intégration du modèle fine-tuné Run1 dans le backend de la plateforme a été réalisée avec succès.

Le modèle est chargé en BF16 avec son adaptateur LoRA fusionné et peut générer des réponses via `RealLLMClient`.

Les 15 tâches de génération ont été exécutées sans erreur technique. Les réponses P1 et P2 correspondent aux réponses de référence. Une différence de performances en termes de latence et de débit a toutefois été observée.

La prochaine étape consiste à approfondir l'évaluation de la qualité des réponses et à vérifier la compatibilité du backend avec l'application complète.