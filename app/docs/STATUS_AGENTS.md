# État d'avancement : Piste 4 (Agents)

**Auteur :** Ikrame Houzane (D)
**Date :** 11 décembre 2026
**Branche :** `feature/agents-langgraph`
**Statut :** agents et expérience Q3 terminés ; fusion dans `main` à faire ; limites connues en section 6.

## 1. Ce qui est en place

- **Point d'entrée** : `run_pipeline(task, code, language, mode, llm)` dans `agents/pipeline.py`.
- **Agents** : analyse, génération de tests, documentation, revue. L'analyse statique (`ast`) est la source des problèmes signalés.
- **Graphe LangGraph** : en `multi_agent`, seule la chaîne utile est exécutée. Pour `generate_tests` : analyse puis tests, l'analyse étant transmise à l'agent de tests.
- **MCP** : serveur en lecture seule (`mcp_server.py`, `safe_fs.py`, avec les corrections de sécurité de Fati, C), client et analyse de dépôt.
- **Sécurité** : masquage des secrets et filtre d'injection de prompt (protection partielle, voir section 6).
- **Prompts** : version `v1.2`.

## 2. Tests

82 tests passent, 1 est ignoré (liens symboliques sous Windows). Le workflow GitHub Actions lance Ruff et pytest.

## 3. Expérience Q3 : un agent ou plusieurs ?

**Tâche :** génération de tests sur 10 fonctions Python fixées. Un fichier de tests est **valide** s'il passe sur le code correct et échoue sur une version volontairement buggée.

**Modèle :** Qwen2.5-Coder-1.5B-Instruct + Run 1 de A (SHA-256 `02ec1511…`), bf16, adaptateur fusionné, décodage glouton, 512 tokens maximum, Kaggle Tesla T4. Contrôle : 7/7 réponses identiques à la référence de A. Code : commit `2af0e98` ; backend `qwen_run1.py` de B, commit `a6e3907`.

| Mode | Passe sur le code correct | Valide | Appels | Tokens entrée | Tokens sortie | Latence (s) |
|---|---|---|---|---|---|---|
| Squelette seul (sans modèle) | 4/10 | 0/10 | 0 | 0 | 0 | non mesurée |
| Single-agent | 6/10 | 6/10 | 1 | 188,5 | 108,0 | 5,9 |
| Multi-agent | 6/10 | 6/10 | 2 | 467,8 | 277,4 | 15,2 |

(Tokens et latence : moyennes par fonction.)

**Comparaison fonction par fonction**

| Résultat | Fonctions |
|---|---|
| Valide dans les deux modes (4) | addition, est_pair, maximum, somme_liste |
| Valide en single seulement (2) | compte_voyelles, moyenne |
| Valide en multi seulement (2) | factorielle, compte_mots |
| Valide dans aucun mode (2) | inverse_chaine, est_palindrome |

**Conclusion.** Sur ce jeu, le multi-agent n'améliore pas la qualité (6/10 contre 6/10) pour environ 2,6 fois plus de latence, 2,5 fois plus de tokens en entrée et 2,6 fois plus en sortie.

**Cause des échecs.** Les 8 fichiers non valides échouent déjà sur le code correct : le modèle a écrit au moins une attente fausse (exemple : 13 mots pour « Bonjour tout le monde »), ou un cas que la fonction ne gère pas (entier passé à `est_palindrome`).

**Observation.** En multi-agent, 9 fichiers sur 10 recopient la fonction avec une docstring, contre 0 en single-agent. Hypothèse : la remarque « pas de docstring » transmise par l'analyse en est la cause et gonfle les tokens de sortie. Non vérifié.

**Limites.** 10 fonctions simples, un seul bug par fonction, un seul modèle, une seule exécution. Une seule attente fausse invalide tout le fichier. La consigne « ne pas importer ni réécrire les fonctions » (v1.2) a été ajoutée après une première mesure sur ces mêmes fonctions, et le modèle ne la respecte pas toujours. Les anciennes mesures Q3 (modèle en 4 bits, autre protocole) sont abandonnées.

**Données :** [q3_quality.json](data/q3_quality.json) (tests générés et réponses brutes). Notebook : https://www.kaggle.com/code/ikramehouzane/q3-final-experiment-run1

## 4. Preuves d'intégration avec le modèle réel (Qwen + LoRA)

Le pipeline d'agents a été testé avec succès sur Kaggle (GPU Tesla T4) en utilisant le `RealLLMClient` et les adaptateurs LoRA (`run1` et `run2a`) fournis par la Piste 2.

- **Lien du notebook Kaggle (reproductible) :** https://www.kaggle.com/code/ikramehouzane/integration-agents-realllmclient-success
- **Résultat observé :** Qwen a généré une analyse sémantique pertinente. Latence réelle mesurée : ~17,4 secondes. Tokens : 93 en entrée, 160 en sortie.
- **Capture d'écran :** 
  ![Preuve d'intégration](images/preuve_integration_qwen_lora.png)

## 5. Preuve d'intégration avec le backend (API FastAPI)

L'API FastAPI de Fati a été testée en local avec mon module d'agents. La requête `POST /analyze` a bien été validée (Code 200), confirmant que nos contrats de données sont 100% compatibles.

- **Capture d'écran :** 
  ![Preuve d'intégration avec le backend](images/preuve_integration_backend_fati.png)

## 6. Limites connues

- Les tests générés sont exécutés dans un sous-processus avec délai, mais sans bac à sable (réseau et disque accessibles).
- Le filtre d'injection se contourne facilement (exemple : « Ignore your previous instructions »).
- L'analyse de dépôt affiche toujours 0 problème et n'applique pas le filtre d'injection.
- La revue indique toujours `line: 1` (la vraie ligne est dans le message).
- Le mode de contexte réduit ne garde que les signatures : il signale à tort des docstrings manquantes.
- Le journal `logger.py` n'est appelé par aucun agent.
- `ToolNotAllowedError` est un garde-fou prévu : en usage normal, il ne se déclenche pas.

## 7. Reste à faire

- Pull request vers `main`.
- Corriger l'analyse de dépôt et les numéros de ligne de la revue.
- Section « Agents » du rapport et démo.
