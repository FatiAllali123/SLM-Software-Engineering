# État d'avancement : Piste 4 (Agents)

**Auteur :** Ikrame Houzane (D)
**Date :** 30 novembre 2026
**Branche :** `feature/agents-langgraph`
**Statut :** ✅ Terminé. Toutes les expériences et intégrations sont validées.

## 1. Ce qui est fait et sécurisé

L'architecture de la Piste 4 est complète et testée. Le code est push sur la branche `feature/agents-langgraph`.

### Architecture du Pipeline
- **Point d'entrée** : `agents/pipeline.py` contient la fonction `run_pipeline(task, code, language, mode, llm)`.
- **Conformité** : Respecte à 100 % le contrat d'API v1.0 (sections 10 et 11) défini par la Piste 3 (C).
- **Format de sortie** : Renvoie un dictionnaire avec les clés `result`, `metrics` et `trace`.
- **Gestion des erreurs** : Lève `AgentInvalidInputError` (code `INVALID_INPUT`) pour les erreurs de syntaxe sur `/generate-tests`. Pour `/analyze` et `/review`, renvoie une issue structurée.

### Les Agents (Basés sur le module `ast` et le LLM)
- **Analyse (`analysis.py`)** : Analyseur statique avancé (`AdvancedCodeVisitor`) qui extrait les fonctions, arguments, numéros de ligne, et détecte les problèmes (docstring manquante, fonctions trop longues, `print`). Inclut une logique de **retry** si le LLM renvoie un JSON invalide.
- **Génération de tests (`test_generation.py`)** : Générateur intelligent de squelettes `pytest` (`PytestSkeletonGenerator`). Valide la sortie du LLM avec `ast.parse` (si le LLM hallucine, garde le squelette sûr).
- **Documentation (`documentation.py`)** : Agent bonus qui génère des docstrings pour les fonctions qui n'en ont pas.
- **Revue (`review.py`)** : Détecte les mauvaises pratiques et renvoie un verdict honnête (`approve` ou `request_changes`).
- **Modes** : `single_agent` (1 appel) ou `multi_agent` (4 appels successifs via le graphe LangGraph).

### Qualité, Sécurité et Tests
- **20 tests unitaires** passent au vert (dans `agents/test_agents.py` et `agents/test_pipeline.py`).
- **Sécurité** : Filtres `SecretFilter` (masque les mots de passe/clés API) et `InjectionFilter` (bloque les tentatives de prompt injection).
- **LLMOps** : Prompts versionnés (`PROMPT_VERSION = "v1.0"`) et logger JSONL (`agents/logger.py`) qui trace chaque étape.
- **Contrat d'API** : L'exception `ToolNotAllowedError` est levée si un outil hors liste blanche est demandé.

### Expérience Q3 (Single vs Multi-Agent)
- Le script `agents/final_q3_experiment.py` et le dataset `agents/q3_dataset.json` (10 tâches) sont prêts.
- Les **vrais chiffres** ont été obtenus avec le modèle fine-tuné de Mina (A, **Run 1**) sur Kaggle GPU T4.

## 2. Résultats finaux de l'expérience Q3 (avec le Run 1 de A)

L'expérience a été réalisée sur les 10 tâches du dataset `agents/q3_dataset.json` avec le modèle Qwen2.5-Coder-1.5B fine-tuné (adapter `run1` de A, le modèle officiellement choisi par l'équipe), sur Kaggle GPU T4.

| Métrique | Single-Agent | Multi-Agent | Surcoût |
|---|---|---|---|
| Temps moyen (s) | 28.39 | 90.32 | +218.1 % |
| Tokens d'entrée moyens | 247.5 | 609.0 | +146.1 % |
| Tokens de sortie moyens | 264.6 | 851.5 | +221.7 % |

**Interprétation :** Le mode Multi-Agent consomme environ 3 fois plus de ressources que le Single-Agent. Il devra donc apporter une réelle plus-value en qualité pour être justifié dans le cadre du projet.

**Preuves :**
- **Données brutes :** [final_q3_table.json](data/final_q3_table.json)
- **Notebook Kaggle (reproductible) :** [Q3_Final_Experiment_Run1](https://www.kaggle.com/code/ikramehouzane/q3-final-experiment-run1)
- **Capture d'écran :** 
  ![Preuve Q3 avec le Run 1](images/preuve_q3_run1.png)

## 3. Preuves d'intégration avec le modèle réel (Qwen + LoRA)

Le pipeline d'agents a été testé avec succès sur Kaggle (GPU Tesla T4) en utilisant le `RealLLMClient` et les adaptateurs LoRA (`run1` et `run2a`) fournis par la Piste 2.

- **Lien du notebook Kaggle (reproductible) :** https://www.kaggle.com/code/ikramehouzane/integration-agents-realllmclient-success
- **Résultat observé :** Qwen a généré une analyse sémantique pertinente. Latence réelle mesurée : ~17,4 secondes. Tokens : 93 en entrée, 160 en sortie.
- **Capture d'écran :** 
  ![Preuve d'intégration](images/preuve_integration_qwen_lora.png)

## 4. Preuve d'intégration avec le backend (API FastAPI)

L'API FastAPI de Fati a été testée en local avec mon module d'agents. La requête `POST /analyze` a bien été validée (Code 200), confirmant que nos contrats de données sont 100% compatibles.

- **Capture d'écran :** 
  ![Preuve d'intégration avec le backend](images/preuve_integration_backend_fati.png)

## 5. Ce qui reste à faire

### Travaux en cours
- **Documentation** : Préparation de la section "Agents" pour le rapport final (README).
- **Démo de 5 minutes** : Préparation du script de démonstration en direct.
- **Attente de Fati (C)** : Confirmation finale de l'intégration de bout en bout après qu'elle ait branché `run_pipeline` dans sa route `/analyze`.

## 6. Instructions pour les autres membres

- **Fati (C)** : Tu peux utiliser `run_pipeline` directement depuis `agents.pipeline`. Les exceptions `AgentInvalidInputError` et `ToolNotAllowedError` sont levées avec les bons codes.
- **Salma (B)** : L'interface `LLMClient` est définie dans `agents/llm_protocol.py`. Ton `RealLLMClient` est parfaitement compatible (validé par les tests).