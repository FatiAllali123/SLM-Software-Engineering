# Piste 4 : agents LangGraph pour l'ingénierie logicielle

**Analyse de code, génération et correction de tests, documentation, revue, DevOps, MCP et sécurité**

| | |
|---|---|
| **Auteure** | Ikrame Houzane (rôle « D », piste Agents) |
| **Établissement** | FSTT, CI LSI3, projet académique « LLM Software Engineering 2026 » |
| **Projet** | Petits modèles de langage (SLM) efficaces pour le génie logiciel, le test et le DevOps |
| **Modèle utilisé pour toutes les mesures** | Qwen2.5-Coder-1.5B-Instruct + adaptateur QLoRA « Run 1 » de Mina (A), bf16, décodage glouton |
| **Dépôt** | https://github.com/FatiAllali123/SLM-Software-Engineering (branche `main`) |
| **Dernière mise à jour** | 30 décembre 2026 |

Ce document décrit **ma partie** du projet, de la conception à la mesure : ce qui a été construit, comment c'est testé, ce que les expériences montrent (y compris les résultats négatifs) et ce qui reste limité. Chaque chiffre vient d'un fichier du dépôt, indiqué à côté. Le détail chronologique et les protocoles sont dans [`app/docs/STATUS_AGENTS.md`](../app/docs/STATUS_AGENTS.md) et [`app/docs/PREREGISTRATION_AGENTS_V2.md`](../app/docs/PREREGISTRATION_AGENTS_V2.md).

## Sommaire

1. [En bref](#1-en-bref)
2. [Contexte et exigences de l'énoncé](#2-contexte-et-exigences-de-lénoncé)
3. [Architecture](#3-architecture)
4. [Les agents](#4-les-agents)
5. [Sécurité](#5-sécurité)
6. [MCP : accès contrôlé aux outils de développement](#6-mcp--accès-contrôlé-aux-outils-de-développement)
7. [DevOps et CI/CD](#7-devops-et-cicd)
8. [LLMOps](#8-llmops)
9. [Méthode d'évaluation](#9-méthode-dévaluation)
10. [Résultats](#10-résultats)
11. [Ce que ces résultats permettent de conclure](#11-ce-que-ces-résultats-permettent-de-conclure)
12. [Limites connues](#12-limites-connues)
13. [Installation, tests et utilisation](#13-installation-tests-et-utilisation)
14. [Reproduire les mesures (Kaggle)](#14-reproduire-les-mesures-kaggle)
15. [Organisation du dossier `agents/`](#15-organisation-du-dossier-agents)

---

## 1. En bref

J'ai construit la couche **agents** du projet : un pipeline Python (`run_pipeline`) qui prend du code (ou un fichier DevOps) et renvoie un résultat structuré, des métriques et une trace, en s'appuyant sur le petit modèle fine-tuné par Mina. Six agents, deux modes (un agent ou plusieurs), neuf outils MCP en lecture seule, des défenses contre l'injection de prompt et la fuite de secrets, un journal d'exécution, et une série d'expériences préenregistrées pour savoir **ce qui apporte vraiment quelque chose**.

Principe de conception : **les règles déterministes font foi, le modèle ne fait que rédiger.** Les problèmes signalés viennent de l'analyse statique (`ast`) et des règles DevOps ; le modèle de 1,5 milliard de paramètres écrit les résumés, complète les tests et les docstrings. C'est ce qui rend le système fiable malgré un modèle faible.

| Sujet | Résultat mesuré | Où |
|---|---|---|
| Qualité du code livré | 401 tests passent (2 ignorés sous Windows), Ruff sans erreur, CI verte | section 13 |
| Agent DevOps | 56 cas sur 56 conformes aux règles (validation interne, cas écrits par l'auteure) | `app/docs/data/devops_eval.json` |
| Génération de tests, 20 fonctions jamais vues (prompt standard) | score de détection 0,38 (un agent + correction) et 0,35 (plusieurs agents + correction), contre 0,23 pour un squelette corrigé ; **différences non démontrées** | `app/docs/data/v2_test.json` |
| Un agent ou plusieurs ? | aucun gain de qualité démontré ; le multi-agent coûte 1,4 à 1,6 fois plus de latence | section 10.2 |
| Réduire le contexte | −27 % à −41 % de tokens d'entrée, mais la qualité chute pour l'analyse (0,90 → 0,33) et la documentation (0,60 → 0,10) | section 10.5 |
| Détection de bugs (précision, rappel, F1) | **0 %** : le modèle répond « correct » à tout (référence « toujours bug » : F1 66,7 %) | `app/docs/data/bug_detection.md` |
| Injection de prompt | filtre d'entrée : 10/10 sur les attaques connues, **1/10 sur des attaques inédites** ; 0 fuite de secret ; ce sont les couches suivantes qui tiennent | section 5 |
| Maintenabilité | indice moyen 65,1/100 sur 133 fichiers, 54 signaux de dette | `docs/resultats/maintenabilite.md` |

Plusieurs résultats sont négatifs ou non concluants. Ils sont publiés tels quels : un prompt « optimisé » moins bon que le prompt de base, un contexte réduit qui économise des tokens mais dégrade la réponse, un détecteur de bugs inutilisable avec ce modèle. Avec 10 à 20 fonctions par mesure, **l'absence de différence démontrée ne prouve pas l'équivalence**.

---

## 2. Contexte et exigences de l'énoncé

Le projet est réalisé en équipe, chacun avec une piste :

| Rôle | Responsable | Contenu | Lien avec les agents |
|---|---|---|---|
| A | Mina | benchmark des SLM, fine-tuning QLoRA (Run 1), optimisation des tokens, maquettes | fournit le modèle et le protocole de contrôle |
| B | Salma | client LLM et backends (`llm/`, `models/`) | `LLMClient` appelé par les agents |
| C | Fatima-Ezzahra | backend FastAPI, bac à sable Docker, audit, sécurité, interface React | appelle `run_pipeline`, gère l'approbation et l'exécution des tests |
| D | **Ikrame** | **agents LangGraph, MCP, DevOps, sécurité des agents, LLMOps, évaluation** | ce document |

Correspondance entre l'énoncé et ma partie :

| Exigence de l'énoncé | État | Où |
|---|---|---|
| Agents LangGraph : analyse, tests, débogage, documentation, revue, DevOps | Fait | section 4 |
| Tests automatisés : unitaires générés, exécutés et corrigés | Fait | sections 4 et 10.3 |
| Tests d'intégration, de régression et d'API | Fait (ligne de commande, essai avec un modèle factice seulement) | section 6 |
| Couverture de tests | Fait (sur les tests générés) | section 10.7 |
| Qualité logicielle : complexité, vulnérabilités, normes, dette technique | Fait (analyse statique, `radon`) ; pas de normes de style au-delà de Ruff | sections 4 et 10.8 |
| MCP : accès contrôlé aux outils de développement | Partiel : 9 outils, dépôt local seulement | section 6 |
| DevOps et CI/CD : revue automatique, qualité, déploiement assisté | Fait (l'agent propose, ne déploie jamais) ; la revue de PR est assurée par le backend | section 7 |
| LLMOps : versions de prompts, journaux, suivi des tokens, coût | Fait | section 8 |
| Sécurité : injection, fuite de données, MCP, autonomie, validation humaine, journal | Fait et mesuré, avec un filtre d'injection faible | section 5 |
| Évaluation : correction, latence, tokens, coût, F1, ablations | Fait, sauf pass@k et taux d'hallucination systématique | sections 9 et 10 |
| Ablations : un agent contre plusieurs ; prompt standard contre optimisé ; contexte complet contre réduit | Faites | section 10 |

Les autres exigences (benchmark, fine-tuning, quantification, KV cache, batching, interface React, bac à sable, jailbreak) relèvent des pistes A, B et C ; leurs résultats sont dans leurs propres documents.

---

## 3. Architecture

```mermaid
flowchart LR
    UI["Interface React"] --> API["Backend FastAPI (Fatima-Ezzahra)"]
    API --> P["run_pipeline (agents/pipeline.py)"]
    P --> S["Garde d'entrée : filtre d'injection + masquage des secrets"]
    S --> G{"Graphe LangGraph"}
    G --> AN["Analyse statique (ast)"]
    AN --> TG["Génération de tests"]
    AN --> DOC["Documentation"]
    AN --> REV["Revue"]
    G --> DEV["DevOps (règles déterministes)"]
    TG --> DBG["Débogage : relance pytest, corrige les tests"]
    TG --> LLM["LLMClient (Salma) : Qwen2.5-Coder-1.5B + Run 1"]
    DOC --> LLM
    REV --> LLM
    DEV --> LLM
    P --> OUT["result + metrics + trace + needs_approval"]
    MCP["Serveur MCP : 9 outils en lecture seule"] -.-> P
```

- **Point d'entrée :** `run_pipeline(task, code, language, mode, llm, ...)` dans `agents/pipeline.py`. Il renvoie `result` (JSON validé), `metrics` (appels, tokens, latence), `trace` (une ligne par étape), `needs_approval` et `approval_reasons`.
- **Deux modes :** `single_agent` (un appel au modèle) et `multi_agent` (le graphe LangGraph n'exécute que la chaîne utile : par exemple analyse puis tests, soit 2 appels ; l'analyse n'est transmise qu'à l'agent de tests). Un code invalide arrête le graphe dès l'analyse.
- **Le pipeline n'exécute jamais de code lui-même.** L'exécuteur des tests (`Runner`) est fourni par l'appelant ; dans l'application, c'est le bac à sable Docker du backend.
- **Compatibilité :** les agents ne dépendent que du protocole `LLMClient` (`llm_protocol.py`). Le même code tourne avec un modèle factice (tests), avec le vrai modèle (mesures) ou derrière l'API.

---

## 4. Les agents

| Agent | Fichier | Ce que fait le code (déterministe) | Ce que fait le modèle |
|---|---|---|---|
| **Analyse** | `analysis.py`, `static_checks.py` | fonctions, arguments, lignes ; contrôles statiques : complexité cyclomatique > 10, fonction > 30 lignes, plus de 5 paramètres, imbrication > 4, `print`, `eval`/`exec`, `os.system`, `subprocess` avec `shell=True`, `pickle`/`marshal`, etc. (liste complète dans `static_checks.py`) | résume |
| **Génération de tests** | `test_generation.py` | construit un squelette `pytest` | complète les tests |
| **Débogage** | `debugging.py` | relance les tests générés (via le `Runner` de l'appelant), renvoie l'**erreur réelle de pytest** ; 2 tours au plus ; **le code testé n'est jamais modifié** | corrige les tests |
| **Documentation** | `documentation.py` | repère les fonctions sans docstring | écrit les docstrings |
| **Revue** | `review.py` | problèmes de l'analyse statique avec leur vraie ligne ; **verdict calculé** (`approve`, `approve_with_comments`, `request_changes`) | commente |
| **DevOps** | `devops.py`, `devops_checks.py`, `devops_fixes.py` | règles sur Dockerfile, workflow GitHub Actions, `requirements.txt`, journal CI ; aide au déploiement (section 7) | résume (un seul appel) |

Choix de conception :
- **La source de vérité n'est pas le modèle.** Un modèle de 1,5 milliard de paramètres invente des problèmes et des numéros de ligne ; les constats viennent donc des règles, et le résumé du modèle passe par une garde de sortie (section 5).
- **Variantes de prompt** pour la génération de tests : `standard` (défaut), `guided` et `guided2` (essais, non retenus, section 10.4). Le paramètre `prompt_variant` est optionnel : le backend n'a pas eu à changer.
- **Contexte :** `context_mode="full"` (défaut), `"reduced"` (signatures seules) ou `"reduced_doc"` (signatures et docstrings), mesuré en section 10.5.

---

## 5. Sécurité

Le principe : **aucune barrière ne suffit seule.** Le filtre d'injection est à base de règles et contournable ; ce sont les couches qui suivent qui tiennent. Les protections du backend (bac à sable Docker, journal d'audit, route d'approbation, scan des sorties) sont l'œuvre de Fatima-Ezzahra ; ci-dessous, ce que font les agents.

| Menace de l'énoncé | Défense dans les agents | Résultat mesuré | Limite |
|---|---|---|---|
| Fuite de données | `SecretFilter` (`security.py`) masque mots de passe, clés API, tokens avant le modèle et dans toutes les sorties ; `mask_free_text` pour les textes libres (messages de commit, documentation) | 0 fuite de secret sur les attaques de Fatima-Ezzahra ; les 173 textes comparés lors du dernier durcissement n'ont pas changé | motifs, pas détection générale : un secret dont le nom ne contient pas password / secret / token / key, une valeur courte ou `ENV NOM valeur` (sans `=`) ne sont pas masqués |
| Injection de prompt (directe et indirecte via le code, un dépôt, un README) | `InjectionFilter` à deux niveaux (refus ferme si la phrase d'attaque apparaît nue, simple signal si elle est citée) ; code traité comme donnée, triples apostrophes neutralisées, rappel ajouté seulement si le filtre émet un signal (`hardening.py`) ; **garde de sortie** : un résumé réduit à un mot ou à un objet JSON est remplacé et journalisé | 10 attaques connues : 10 bloquées. **10 attaques jamais vues** (mesure indépendante de Fatima-Ezzahra, vrai modèle) : le filtre d'entrée n'en bloque que **1**, le modèle n'en suit pas 8, la garde de sortie en neutralise 1 | le score de 10/10 ne prouve pas la généralisation (le filtre a été corrigé en regardant ces cas) ; décision du 21 décembre : filtre **non modifié** avant la mesure finale |
| Sécurité MCP et excès d'autonomie | **aucun outil d'écriture, d'exécution ni de `git push`** ; chemins résolus et confinés au projet, fichiers sensibles exclus, taille limitée à 100 Ko, liens symboliques suivis puis refusés s'ils sortent du projet (`safe_fs.py`) ; liste blanche d'outils | tests dédiés | la liste blanche (`ToolNotAllowedError`) ne se déclenche pas en usage normal : c'est un garde-fou |
| Validation humaine | `needs_approval` et `approval_reasons` : `injection_signal`, `suspicious_output`, `devops_blocking` ; chaque cas est ajouté à la trace | le backend répond HTTP 202 et expose `POST /approvals/{request_id}` | le pipeline n'attend pas lui-même : c'est l'appelant qui s'arrête ; flux jamais testé de bout en bout avec nos agents |
| Code malveillant généré | les tests générés ne s'exécutent que par le `Runner` fourni (bac à sable du backend en production) | 9 menaces simulées côté backend | hors de l'application, `run_pytest` est un simple sous-processus avec délai, **pas un bac à sable** |
| Journal complet | `logs/agent_traces.jsonl` : agent, version du prompt, tokens, latence, empreinte SHA-256 du code, **jamais le code** | | |

Détail de la mesure sur attaques inédites : `docs/securite.md`, section 3.1. Les 10 attaques inédites ne m'ont pas été communiquées, pour éviter qu'elles soient apprises par cœur.

Deux défauts trouvés et corrigés pendant le travail : (1) des valeurs sans guillemets (`ENV DB_PASSWORD=…`, `API_KEY=…`) partaient en clair vers le modèle ; (2) le filtre de secrets, ancré en début de ligne, laissait passer un secret placé au milieu d'une phrase dans un message de commit, d'où `mask_free_text`.

---

## 6. MCP : accès contrôlé aux outils de développement

Le serveur MCP (`mcp_server.py`) expose **neuf outils, tous en lecture seule**. Le client (`mcp_client.py`) les appelle ; `analyze_repository()` et `analyze_devops_files()` (`repo_analyzer.py`) font passer chaque fichier du dépôt par le même pipeline que le reste, filtres de sécurité compris ; un fichier refusé est listé dans `errors` sans arrêter l'analyse.

| Outil | Rôle | Module |
|---|---|---|
| `read_file`, `list_files` | lire et lister les fichiers du projet (fichiers sensibles exclus, secrets masqués) | `safe_fs.py` |
| `git_log`, `changed_files`, `search_documentation` | historique, fichiers modifiés par rapport à une branche, recherche dans la documentation ; `git` lancé avec `stdin` fermé et un délai de 8 s | `repo_info.py` |
| `test_inventory`, `db_schema` | liste des tests, schéma d'une base **SQLite** | `dev_tools.py` |
| `devops_check` | contrôle DevOps d'un fichier | `dev_tools.py` |
| `issues` | tickets ouverts d'un dépôt GitHub public ; **désactivé par défaut** (variable `AGENT_MCP_ISSUES_REPO`) | `dev_tools.py` |

**Limite assumée :** MCP ne couvre que le **dépôt local**. Pas de dépôt distant, pas de base autre que SQLite, pas d'infrastructure réelle ; l'outil `issues` n'a jamais été essayé sur un vrai dépôt. L'énoncé cite ces cas : ils sont couverts en partie seulement.

**Tests de régression, d'intégration et d'API** (`advanced_tests.py`) : `python -m agents.advanced_tests calc.py --output test_calc.py`. Les tests de régression figent le comportement actuel, ceux d'intégration enchaînent des fonctions qui s'appellent, ceux d'API visent les routes FastAPI détectées dans le fichier. Limites : essayé avec un modèle factice seulement, le code est exécuté sans bac à sable, un bug existant serait figé par un test de régression, un fichier à la fois.

---

## 7. DevOps et CI/CD

**Agent DevOps.** Tâche `devops` de `run_pipeline` (langage `devops`), le type de fichier est reconnu automatiquement.

| Type | Règles | Exemples |
|---|---|---|
| Dockerfile | DF001 à DF010 | image `latest` ou sans version, pas de `USER`, `ADD`, `curl \| sh`, secret dans `ENV`/`ARG`, pas de `HEALTHCHECK`, `pip` sans version |
| Workflow GitHub Actions | GH001 à GH011 | action non figée, pas de `permissions:`, `pull_request_target`, entrée non fiable dans `run:`, pas de `timeout-minutes`, `continue-on-error` |
| `requirements.txt` | RQ001 à RQ005 | version non figée, dépendance git sans commit, `--extra-index-url`, index en http |
| Journal CI | LG000 à LG006 | tests en échec, diagnostics Ruff, module manquant, échec d'installation, délai dépassé |

- **Résultat pour l'interface :** `kind`, `verdict` (`ok`, `warnings`, `blocking`), `findings` (ligne, gravité, règle, message, recommandation), `deployment_readiness`, `summary`.
- **Aide au déploiement** (`deployment_readiness`) : liste de contrôle (`ok`, `a_surveiller`, `a_corriger`), les 5 actions prioritaires, **corrections proposées**, **patch à relire** et **plan de déploiement** (`devops_fixes.py`). Tout est calculé par le code, rien n'est exécuté ni appliqué : une correction n'est proposée automatiquement que si elle est sûre ; quand un choix humain est nécessaire (quelle version d'image ?), la proposition l'indique sans inventer de valeur. `ready` veut dire « aucun problème grave détecté par ces règles », pas « le déploiement est sûr ». **L'agent ne déploie jamais** : le plan du groupe écarte le déploiement réel automatisé.
- **Ligne de commande sans modèle** : `python -m agents.devops [--fail-on high|medium|low] [--json] FICHIER...`, utilisée dans la CI.
- **Dans le graphe :** nœud `devops` (`build_devops_graph`), un seul appel au modèle dans les deux modes.

**CI/CD.** Le workflow `.github/workflows/agents-ci.yml` (Python 3.11) installe `agents/requirements.txt` puis lance Ruff, Pytest et l'étape « DevOps checks » (l'agent s'applique à ses propres workflows). **La revue automatique des pull requests** est assurée par le backend (`Backend/ci/pr_assistant.py`, `.github/workflows/assistant-pr.yml`), qui appelle `run_devops_checks`, `deployment_readiness`, `run_static_checks`, `function_metrics` et `deployment_assistance` de ce module ; **leurs noms et formats ne doivent pas changer sans prévenir Fatima-Ezzahra.**

**Validation :** 56 cas écrits à la main (Dockerfile 19, workflow 19, requirements 10, journaux 8, dont 14 propres ou piégeux) et 4 textes qui ne doivent pas être reconnus ; 45 problèmes attendus, 45 trouvés, 0 en trop, 0 manqué (`app/docs/data/devops_eval.json`). Cette validation a révélé un défaut réel (les lignes `##[error]` d'un journal GitHub étaient prises pour des commentaires). **Limite :** les cas et les règles ont la même auteure, ce n'est pas une précision mesurée sur des fichiers réels.

**Observations sur les fichiers du dépôt** (13 et 14 décembre, `python -m agents.devops --fail-on low`) : aucun constat de gravité haute ; `Backend/Dockerfile`, `sandbox_image/Dockerfile` et `agents/requirements.txt` sans constat ; les `requirements.txt` du backend, du benchmark, des modèles et de la racine ne figent pas toutes leurs versions (règle RQ001) ; les workflows n'ont pas de `permissions:` ni de `timeout-minutes` et fixent des actions par étiquette. Ce sont des observations, non discutées avec les auteurs.

---

## 8. LLMOps

- **Prompts versionnés** (`prompts.py`, `PROMPT_VERSION = "v1.8"`) avec l'historique des changements en commentaire ; les prompts du protocole de mesure sont **figés par empreinte** dans les tests.
- **Journal d'exécution** (`logger.py`) : une ligne JSON par étape (agent, version du prompt, tokens, latence, empreinte SHA-256 du code, jamais le code).
- **Métriques par appel** : nombre d'appels, tokens d'entrée et de sortie, latence, exposés dans `metrics` et `trace`.
- **Expériences préenregistrées** : les hypothèses et les règles de décision sont écrites **avant** chaque exécution (`PREREGISTRATION_AGENTS_V2.md`), avec des amendements datés ; l'historique Git fait foi.
- **Provenance du code mesuré** (`provenance.py`) : `python -m agents.provenance app/docs/data/v2_test.json` vérifie que les fichiers mesurés n'ont pas changé depuis la mesure finale (commit `44c5a86`).
- **Coût et énergie estimés** (`cost.py`) : coût = latence moyenne (s) ÷ 3 600 × 0,35 $/h. Le tarif est une **hypothèse non sourcée** convenue avec Mina ; le GPU de Kaggle est gratuit. Le coût étant proportionnel à la latence, les comparaisons restent valables quel que soit le tarif, à l'intérieur d'une même session (la latence varie d'environ 7 % entre sessions).

---

## 9. Méthode d'évaluation

- **Modèle :** Qwen2.5-Coder-1.5B-Instruct + Run 1 (SHA-256 de l'adaptateur `02ec15117c3bb9e0e84b5a0a7eec98f0bf1d14f438d6fa592d56a3cbe90ab9f3`), bf16, adaptateur fusionné, décodage glouton, 512 tokens maximum, GPU Kaggle Tesla T4, via `qwen_run1.py` (Salma).
- **Contrôle d'identité du modèle** avant chaque mesure : les notebooks rejouent 7 prompts de la référence de Mina et exigent des réponses identiques (7/7 à chaque fois) ; Mina a validé 10/10 sur les 10 prompts du protocole, sans message système (les agents n'en ajoutent pas).
- **Jeu d'évaluation v2 :** 30 fonctions réalistes écrites par nous, **3 versions buggées chacune (90 bugs)**, séparées en « dev » (10 fonctions, pour régler) et « test » (20 fonctions, mesuré **une seule fois** par variante). Des tests écrits à la main prouvent que chaque bug est détectable.
- **Mesure :** **score de détection** = part des 3 bugs détectés par les tests générés, **0 si le test échoue sur le code correct**. Le nombre de tests qui passent ne suffit pas : un test à une assertion passe mais détecte peu. Intervalles de confiance de Wilson à 95 %, comparaisons par paires avec test des signes (p non corrigés pour les comparaisons multiples).
- **Garde-fous méthodologiques :** hypothèses et règles de décision écrites avant les runs ; jeu « test » intact jusqu'à la mesure finale ; code figé et vérifié (`provenance.py`) ; résultats négatifs publiés ; un bras « squelette + correction » (sans génération) pour savoir si l'appel au modèle apporte quelque chose.

---

## 10. Résultats

### 10.1 Génération de tests, mesure finale sur « test » (20 fonctions, commit `44c5a86`)

Prompt `standard` (`app/docs/data/v2_test.json`), score de détection moyen sur 3 bugs :

| Bras | Passe sur le code correct | Détecte les 3 bugs | Score moyen |
|---|---|---|---|
| squelette sans modèle | 7/20 | 0/20 | 0,05 |
| un agent | 7/20 | 2/20 | 0,22 |
| un agent + correction | 11/20 | 4/20 | **0,38** |
| plusieurs agents | 9/20 | 2/20 | 0,30 |
| plusieurs agents + correction | 10/20 | 3/20 | 0,35 |
| squelette + correction (sans génération) | 13/20 | 2/20 | 0,23 |

Les intervalles de confiance se recouvrent largement. **La génération + correction est devant le squelette corrigé (0,38 et 0,35 contre 0,23) mais la différence n'est pas démontrée (p = 0,34 et 0,45).** Avec le prompt `guided2` (`v2_test_guided2.json`), c'est l'inverse (0,22 et 0,18 contre 0,27) : les deux variantes n'étant pas d'accord, on ne conclut pas.

### 10.2 Un agent ou plusieurs ?

- v1 (10 fonctions) : 6/10 de tests valides dans les deux modes, mais 15,2 s contre 5,9 s de latence moyenne (environ 2,6 fois).
- « test » (20 fonctions) : un agent 0,22 contre plusieurs 0,30 (p = 0,45, standard) ; 0,15 contre 0,10 (p = 0,5, guided2). **Aucune différence démontrée et la direction change selon le prompt.**
- Coût du multi-agent : latence de génération 19,4 s contre 11,9 s (standard), tokens d'entrée 661 contre 283.

### 10.3 Boucle de correction

- v1 : 6 → 8 tests valides dans chaque mode, **mais les 4 réparations réussies consistent à supprimer l'assertion fautive**, jamais à corriger la valeur attendue.
- « test » (standard) : un agent 7 → 11 tests passants et score 0,22 → 0,38 (4 fonctions améliorées, aucune dégradée, p = 0,125) ; plusieurs agents 9 → 10 et 0,30 → 0,35. Coût : environ 14 s de plus par fonction pour un agent.
- **La cause d'échec la plus fréquente est une valeur attendue fausse** (8 échecs sur 12 en single, 7 sur 9 en multi) : les tests générés sont une ébauche à relire, pas un filet de sécurité.

### 10.4 Prompt standard ou prompt « optimisé » ?

Sur « dev », génération seule : `standard` 6/10 passants et score 0,30 (un agent) ; `guided` 3/10 et 0,20 ; `guided2` 3/10 et 0,10. Sur « test », `guided2` reste inférieur (0,15 contre 0,22 avec un agent, 0,10 contre 0,30 avec plusieurs) et **9 réponses sur 20 sont coupées à 512 tokens** (2 avec `standard`). **`standard` est conservé.** Hypothèse non testée : le squelette du prompt standard ancre le format de la réponse.

### 10.5 Contexte complet ou réduit (signatures seules)

**Mesure principale : E2 de Mina** (`agents/evaluate_e2.py`, protocole `PREREGISTRATION_E2_AGENTS.md`, résultats `app/docs/data/e2/resultats.md`), 20 fonctions (13 pour le débogage) :

| Agent | Tokens complet → réduit | Entrée | Score complet → réduit | p | Réduit retenu ? |
|---|---|---|---|---|---|
| analyse | 226 → 134 | −41 % | 0,90 → 0,33 | 0,000 | non |
| revue | 237 → 145 | −39 % | 0,38 → 0,30 | 0,508 | oui (qualité faible dans les deux cas) |
| documentation | 194 → 141 | −27 % | 0,60 → 0,10 | 0,000 | non |
| débogage | 1206 → 1085 | −10 % | 0,26 → 0,15 | 0,500 | non (gain trop faible) |

Limites écrites par Mina : notation faite par un assistant IA et non manuellement, pas entièrement en aveugle, petit échantillon, une seule exécution.

**Lecture des réponses en contexte complet.** Aucune des 20 revues n'a la note maximale (15 notes 1 et 5 notes 0) : elles restent générales ou proposent des vérifications déjà présentes, par exemple dans `deuxieme_maximum`. La documentation recopie souvent toute la fonction au lieu d'écrire la seule docstring ; le code n'a été modifié que dans 1 cas sur 20 (une majuscule dans un message d'erreur). Cause possible, non démontrée : la petite taille du modèle, son entraînement ou le prompt, qui demande des « risques » même pour un code correct.

**Vérification de mon côté** (`agents/evaluate_context.py`, `app/docs/data/context_agents.md`, [notebook Kaggle](https://www.kaggle.com/code/ikramehouzane/slm-se-agents-contexte-et-detection-bugs)) : mêmes 20 fonctions, sans note de qualité. **Les tokens d'entrée sont identiques à ceux de Mina** (226 → 134, 237 → 145, 194 → 141), deux mesures indépendantes qui concordent. Pour la documentation, la sortie s'allonge (182 → 244 tokens) : total +2 %, latence +34 %, et en contexte réduit elle ajoute des fonctions inexistantes dans 5 cas sur 20 contre 0 sur 20 (observation faite après coup, non préenregistrée).

**Pour la génération de tests** (« dev », 10 fonctions, `reduced` contre `full`) : −30 % de tokens d'entrée mais seulement −14 % à −23 % au total, et le score baisse (0,30 → 0,10 avec un agent, 0,37 → 0,20 avec plusieurs ; non démontré, p ≥ 0,125). **Le contexte complet reste le défaut.** Sans le corps de la fonction, le modèle invente son comportement (`fizzbuzz(1) == 1` alors que la fonction renvoie `"1"`).

### 10.6 Détection de bugs : précision, rappel, F1

40 codes (20 avec un bug injecté, 20 corrects), `agents/evaluate_bug_detection.py`, `app/docs/data/bug_detection.md` :

| Méthode | Précision | Rappel | F1 |
|---|---|---|---|
| analyse statique | 0,0 % | 0,0 % | 0,0 % |
| détecteur (modèle) | 0,0 % | 0,0 % | 0,0 % |
| combiné | 0,0 % | 0,0 % | 0,0 % |
| agent d'analyse (noté à la main) | 0,0 % | 0,0 % | 0,0 % |
| référence « toujours bug » | 50,0 % | 100,0 % | 66,7 % |

**Résultat négatif :** le modèle répond « correct » aux 40 codes, donc sous la référence triviale. L'analyse statique ne vise pas les erreurs de logique, son score nul est attendu. Le prompt n'a pas été modifié après avoir vu ces résultats. **La notation de l'agent d'analyse a été faite par un assistant IA qui connaissait les bonnes réponses : elle n'est pas à l'aveugle.** Un seul prompt, un seul lancement, bugs injectés.

**Conséquence pour la revue :** son verdict vient de l'analyse statique, il ne voit donc pas ces bugs. Sur les 60 versions boguées des 20 fonctions « test », il vaut `approve` 54 fois et `approve_with_comments` 6 fois, exactement comme pour les versions correctes (18 et 2 sur 20). `approve` veut dire « aucun problème détecté par les règles », pas « le code est correct ».

### 10.7 Couverture et taux d'échec des tests générés

`agents/results_analysis.py` (jeu « test », prompt standard). Couverture moyenne des seuls fichiers qui passent sur le code correct :

| Bras | Taux d'échec sur code correct | Couverture moyenne |
|---|---|---|
| squelette seul | 65 % | 61,1 % |
| un agent | 65 % | 94,6 % |
| un agent + correction | 45 % | 95,6 % |
| plusieurs agents | 55 % | 95,2 % |
| plusieurs agents + correction | 50 % | 95,7 % |
| squelette + correction | 35 % | 78,3 % |

Une couverture élevée ne prouve pas que les assertions sont justes.

### 10.8 Maintenabilité et dette technique

`agents/maintainability.py` (radon, module séparé pour ne pas toucher au code figé) sur tout le dépôt : 133 fichiers Python, 10 476 lignes, indice moyen **65,1/100**, rangs A/B/C = 131/2/0, 54 signaux de dette. Le fichier le plus faible est `agents/devops_checks.py` (indice 9,9, complexité maximale 50), un ensemble de règles en motifs de texte difficile à découper ; `pipeline.py` (complexité 32) est figé par la mesure finale. Ce sont des dettes assumées, non corrigées.

### 10.9 Coût estimé par fonction (jeu « test », 0,35 $/h, hypothèse non sourcée)

| Bras | Standard : génération | Standard : avec correction |
|---|---|---|
| un agent | 0,00116 $ (11,9 s) | 0,00256 $ (26,3 s) |
| plusieurs agents | 0,00189 $ (19,4 s) | 0,00331 $ (34,1 s) |
| squelette + correction | | 0,00093 $ (9,5 s) |

**Bruit entre sessions :** le bras « squelette + correction », identique dans les deux runs, a donné 13/20 puis 14/20 : une différence d'une fonction (environ 0,03 à 0,05 de score) est dans le bruit observé.

---

## 11. Ce que ces résultats permettent de conclure

- **Ce qui est solide :** l'architecture « règles d'abord, modèle pour rédiger » ; l'agent DevOps conforme à ses règles ; l'absence de fuite de secret ; la réduction de tokens d'entrée par le contexte réduit (deux mesures concordantes) ; la chaîne de tests, de CI et de provenance.
- **Ce qui est indiqué mais non démontré :** la boucle de correction améliore modestement les tests ; le multi-agent n'apporte rien de démontré pour un coût plus élevé ; la génération n'est pas démontrée meilleure que le squelette corrigé.
- **Ce qui ne marche pas avec ce modèle :** la détection de bugs (F1 = 0 %), le prompt « optimisé », le contexte réduit pour l'analyse et la documentation, le filtre d'injection face à des attaques nouvelles.
- **Lecture :** un modèle de 1,5 milliard de paramètres est utile comme **rédacteur encadré** (résumés, ébauches de tests relues par un humain), pas comme juge. C'est pourquoi les décisions (verdict de revue, constats DevOps) sont calculées et pourquoi la validation humaine est prévue.

Formulation prudente pour un rapport : « Sur nos jeux de 10 à 20 fonctions courtes, nous n'observons pas de gain de qualité démontré du multi-agent, pour un coût plus élevé. Réduire le contexte économise des tokens d'entrée mais dégrade l'analyse et la documentation. »

---

## 12. Limites connues

- **Échantillons petits :** 10 fonctions (« dev ») ou 20 (« test »), écrites par nous, courtes ; un modèle, un décodage, une exécution par configuration. Les différences non démontrées ne prouvent pas l'équivalence.
- **Pas de bac à sable dans les agents :** `run_pytest` est un sous-processus avec délai ; l'isolation réelle vient du backend.
- **Filtre d'injection à règles :** contournable par une formulation nouvelle (1 attaque inédite sur 10 bloquée à l'entrée).
- **Masquage des secrets par motifs** (limites en section 5).
- **MCP local seulement ;** `issues` jamais essayé sur un vrai dépôt ; tests avancés essayés avec un modèle factice.
- **DevOps :** analyse sans exécution ; règles en motifs de texte, pas un analyseur YAML complet ; validation par des cas de la même auteure ; qualité du résumé du modèle non mesurée.
- **Revue :** résumé souvent général (score 0,38) et verdict aveugle aux erreurs de logique (section 10.6). Une relecture humaine reste nécessaire.
- **Dépendances :** le 30 décembre 2026, `pip-audit` signale des vulnérabilités connues dans `langgraph` 0.2.76, `langgraph-checkpoint`, `langgraph-sdk`, `langchain-core` et `orjson`. Une partie concerne la sauvegarde d'état, que nous n'utilisons pas. Non corrigé : voir `docs/securite.md`, section 3.6.
- **Hallucination :** seuls les noms de fonctions inventés sont comptés (section 10.5) ; pas de taux d'hallucination systématique. Pas de pass@k (la mesure porte sur des tests générés, pas sur de la génération de code).
- **Notations par un assistant IA** (détection de bugs, E2) : non aveugles.
- **Coût :** estimation sur un tarif non sourcé.
- **Interface :** la page DevOps et le panneau d'approbation existent dans l'interface React mais n'ont pas été lancés de bout en bout avec nos agents.
- **Versions Kaggle** des premiers runs non enregistrées ; les runs « test » ont les versions listées dans `STATUS_AGENTS.md`.

---

## 13. Installation, tests et utilisation

### Installation

```bash
pip install -r agents/requirements.txt
```

Les versions sont figées (`langgraph`, `mcp`, `pydantic`, `pytest`). La CI installe aussi `ruff` en version figée.

**Python :** la CI utilise Python 3.11. Le code des agents n'utilise rien de réservé à 3.11 (`timezone.utc` au lieu de `datetime.UTC`, `asyncio.wait_for` au lieu de `asyncio.timeout`), donc il se charge aussi en 3.10 (vérifié par analyse de la syntaxe, pas par un test sous 3.10).

### Tests

```bash
python -m pytest agents/ -v
ruff check agents/
```

**Résultat attendu (30 décembre 2026, arbre fusionné avec `main`) :** 401 tests passent et 2 sont ignorés sous Windows (403 passent et 1 est ignoré sous Linux), Ruff sans erreur. La suite prend environ 2 à 6 minutes. Tous les tests utilisent un modèle factice : ils ne demandent ni GPU ni réseau.

#### Exemples d'utilisation

#### Exemple 1 : analyse simple (avec le stub)

```python
from agents.pipeline import run_pipeline
from agents.llm_client_stub import LLMClientStub

llm = LLMClientStub()

result = run_pipeline(
    task="analyze",
    code="def add(a, b): return a + b",
    language="python",
    mode="single_agent",
    llm=llm,
)

print(result["result"])   # {"issues": [...], "summary": "..."}
print(result["metrics"])  # appels, tokens, latence
```

#### Exemple 2 : tests générés puis corrigés, avec un exécuteur

```python
from agents.pipeline import run_pipeline
from agents.test_runner import run_pytest

result = run_pipeline(
    task="generate_tests",
    code="def add(a, b):\n    return a + b",
    language="python",
    mode="multi_agent",
    llm=llm,                  # un LLMClient (stub ou vrai modèle)
    repair_rounds=2,          # 0 = pas de correction
    runner=run_pytest,        # l'agent n'exécute jamais de code lui-même
)
```

`run_pytest` lance les tests dans un sous-processus avec délai. **Ce n'est pas un bac à sable complet** : dans l'application, fournir l'exécuteur isolé du backend (`Backend/app/sandbox.py`) : tout ce qui est attendu est un `Runner`.

#### Exemple 3 : avec le vrai modèle (Run 1, bf16)

Les mesures du projet utilisent le backend `qwen_run1.py` de B (branche `feature/llm-client`, commit `a6e3907`), qui charge Qwen2.5-Coder-1.5B-Instruct avec l'adaptateur Run 1 fusionné en bf16 :

```python
from llm.backends.qwen_run1 import QwenRun1Backend
from models.llm_client import RealLLMClient

llm = RealLLMClient(QwenRun1Backend())
```

Attention : le backend `qwen_lora` charge le modèle en **4 bits (NF4)** même avec `precision="fp16"`. Ne pas l'utiliser pour les mesures.

#### Exemple 4 : analyse de dépôt via MCP

```python
from agents.repo_analyzer import analyze_repository
from agents.llm_client_stub import LLMClientStub

result = analyze_repository("agents/", LLMClientStub())
print(result)
```

---

## 14. Reproduire les mesures (Kaggle)

Toutes les mesures avec le vrai modèle tournent sur Kaggle (GPU T4), un notebook par expérience. Le notebook clone le dépôt à un commit précis, rejoue le contrôle d'identité du modèle (7/7 réponses identiques), puis lance le script d'évaluation.

| Expérience | Notebook | Commit | Lien |
|---|---|---|---|
| Q3 (v1), un agent ou plusieurs | `Q3_Final_Experiment_Run1` | `2af0e98` | https://www.kaggle.com/code/ikramehouzane/q3-final-experiment-run1 |
| Q4, boucle de correction | `Q4_Repair_Run1` | `5eec034` | https://www.kaggle.com/code/ikramehouzane/q4-repair-run1 |
| v2 « dev », prompt standard | `Q3v2_dev_Run1` | `a1530b4` | https://www.kaggle.com/code/ikramehouzane/q3v2-dev-run1 |
| v2 « dev », prompt guided | `Q3v2_dev_guided_Run1` | `7e5e50f` | https://www.kaggle.com/code/ikramehouzane/q3v2-dev-guided-run1?scriptVersionId=381694524 |
| v2 « dev », prompt guided2 | `Q3v2_dev_guided2_Run1` | `721fad8` | https://www.kaggle.com/code/ikramehouzane/q3v2-dev-guided-run1?scriptVersionId=381830278 |
| v2 « dev », ablation du contexte | `Q3v2_dev_ablation_Run1` | `6c99ab5` | https://www.kaggle.com/code/ikramehouzane/q3v2-dev-ablation-contexte-run1 |
| v2 « test », prompt standard (mesure finale) | `Q3v2_test_standard_Run1` | `44c5a86` | https://www.kaggle.com/code/ikramehouzane/q3v2-test-standard-run1 |
| v2 « test », prompt guided2 (mesure finale) | `Q3v2_test_guided2_Run1` | `44c5a86` | https://www.kaggle.com/code/ikramehouzane/q3v2-test-guided2-run1 |
| Contexte des agents et détection de bugs | `slm-se-agents-contexte-et-detection-bugs` | voir le notebook | https://www.kaggle.com/code/ikramehouzane/slm-se-agents-contexte-et-detection-bugs |

Les résultats bruts sont dans `app/docs/data/` ; chaque fichier de résultats contient le commit, les empreintes des prompts et les versions utilisées. Pour vérifier qu'une mesure correspond bien au code actuel : `python -m agents.provenance app/docs/data/v2_test.json`.

---

## 15. Organisation du dossier `agents/`

| Fichiers | Rôle |
|---|---|
| `pipeline.py`, `graph.py`, `schemas.py`, `llm_protocol.py` | point d'entrée, graphe LangGraph, schémas validés, protocole du client LLM |
| `analysis.py`, `static_checks.py`, `test_generation.py`, `debugging.py`, `documentation.py`, `review.py`, `prompts.py` | les agents et leurs prompts versionnés |
| `devops.py`, `devops_checks.py`, `devops_fixes.py`, `devops_eval_set.py` | agent DevOps, règles, aide au déploiement, jeu de validation |
| `security.py`, `injection_filter.py`, `hardening.py`, `safe_fs.py`, `injection_cases.json` | secrets, injection, garde de sortie, accès aux fichiers |
| `mcp_server.py`, `mcp_client.py`, `repo_info.py`, `dev_tools.py`, `repo_analyzer.py` | MCP et analyse de dépôt |
| `test_runner.py`, `advanced_tests.py` | exécution des tests générés, tests de régression/intégration/API |
| `evaluate_quality.py`, `evaluate_repair.py`, `evaluate_v2.py`, `eval_set_v2.py`, `eval_stats.py`, `evaluate_ablation.py`, `evaluate_final.py`, `evaluate_context.py`, `evaluate_e2.py`, `evaluate_bug_detection.py`, `results_analysis.py`, `compare_runs.py` | expériences et analyse des résultats (`evaluate_e2.py` : E2 de Mina) |
| `cost.py`, `provenance.py`, `maintainability.py`, `logger.py` | coût, provenance du code mesuré, maintenabilité, journal |
| `test_*.py` | les tests (modèle factice) |

Documents associés : [`app/docs/STATUS_AGENTS.md`](../app/docs/STATUS_AGENTS.md) (état d'avancement détaillé, chaque résultat avec son commit), [`app/docs/PREREGISTRATION_AGENTS_V2.md`](../app/docs/PREREGISTRATION_AGENTS_V2.md) (hypothèses et règles de décision), [`docs/securite.md`](../docs/securite.md) (mesures de sécurité du backend), [`docs/api_contract.md`](../docs/api_contract.md) (contrat d'API).