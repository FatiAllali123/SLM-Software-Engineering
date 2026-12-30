# Agents - Piste 4

Ce module contient les agents du projet, basés sur **LangGraph** et le module natif **`ast`** de Python. Ils analysent, testent, corrigent les tests, documentent et révisent du code Python. L'état d'avancement, les résultats des expériences et les limites sont dans [`app/docs/STATUS_AGENTS.md`](../app/docs/STATUS_AGENTS.md).

## Architecture

Le pipeline s'exécute en deux modes :

- **`single_agent`** : un seul agent exécute la tâche demandée (1 appel au LLM).
- **`multi_agent`** : le graphe LangGraph exécute la chaîne utile (par exemple analyse puis tests, soit 2 appels ; l'analyse seule pour `analyze`). L'analyse n'est transmise qu'à l'agent de tests.

L'analyse statique (`ast`) est la source des problèmes signalés : le LLM n'écrit que les résumés et les commentaires.

| Agent | Fichier | Rôle |
|---|---|---|
| Analyse | `analysis.py` | Fonctions, arguments, numéros de ligne, problèmes détectés par les contrôles statiques. Renvoie du JSON (`issues`, `summary`). |
| Génération de tests | `test_generation.py` | Génère un squelette `pytest`, que le LLM complète. Variantes de prompt : `standard` (défaut), `guided`, `guided2`. |
| Débogage | `debugging.py` | Lance les tests générés (via un `Runner` fourni par l'appelant), renvoie l'erreur réelle de pytest au LLM et fait corriger les **tests** (2 tours au plus). Le code testé n'est jamais modifié. |
| Documentation | `documentation.py` | Génère des docstrings pour les fonctions qui n'en ont pas. |
| Revue | `review.py` | Problèmes issus de l'analyse statique, avec leur vraie ligne ; verdict calculé de façon déterministe (`approve`, `approve_with_comments`, `request_changes`). |
| DevOps | `devops.py`, `devops_checks.py` | Analyse un Dockerfile, un workflow GitHub Actions, un `requirements.txt` ou un journal CI avec des règles déterministes (DF, GH, RQ, LG) ; le modèle ne fait que résumer. Un seul appel au modèle dans les deux modes. **Il analyse et recommande, il n'exécute jamais rien.** |

**Contrôles statiques** (`static_checks.py`) : complexité cyclomatique, longueur de fonction, nombre de paramètres, imbrication, `print`, `eval`/`exec`, `os.system`, `subprocess` avec `shell=True`, `pickle`/`marshal`, `yaml.load` sans `Loader`, `md5`/`sha1`, `except` nu, valeurs par défaut mutables, secrets écrits en dur.

### Intégration MCP

Le module expose un **serveur MCP** (`mcp_server.py`) avec neuf outils, tous en lecture seule (aucun outil d'écriture, d'exécution ni de `git push`) :

- `read_file`, `list_files` : lisent le projet (fichiers sensibles exclus, secrets masqués).
- `git_log`, `changed_files`, `search_documentation` (`repo_info.py`) : historique Git, fichiers modifiés par rapport à une branche, recherche dans la documentation. Les textes libres passent par `mask_free_text`.
- `test_inventory`, `db_schema` (SQLite), `devops_check`, `issues` (`dev_tools.py`) : liste des tests, schéma d'une base, contrôle DevOps d'un fichier, tickets ouverts (**désactivé par défaut**, variable `AGENT_MCP_ISSUES_REPO`, jamais essayé sur un vrai dépôt).

Limite : MCP ne couvre que le dépôt local (pas de dépôt distant, de suivi d'incidents réel ni d'infrastructure).

Un **client MCP** (`mcp_client.py`) permet d'appeler ces outils. `analyze_repository()` (`repo_analyzer.py`) analyse un dépôt entier : chaque fichier passe par le même pipeline que le reste (filtres de sécurité compris), et un fichier refusé est listé dans `errors` sans arrêter l'analyse.

## Installation

```bash
pip install -r agents/requirements.txt
```

Les versions sont figées (`langgraph`, `mcp`, `pydantic`, `pytest`). La CI installe aussi `ruff` en version figée.

**Python :** la CI utilise Python 3.11. Le code des agents n'utilise rien de réservé à 3.11 (`timezone.utc` au lieu de `datetime.UTC`, `asyncio.wait_for` au lieu de `asyncio.timeout`), donc il se charge aussi en 3.10 (vérifié par analyse de la syntaxe, pas par un test sous 3.10).

## Tests

```bash
python -m pytest agents/ -v
ruff check agents/
```

**Résultat attendu (30 décembre 2026, arbre fusionné avec `main`) :** 401 tests passent et 2 sont ignorés sous Windows (403 passent et 1 est ignoré sous Linux), Ruff sans erreur. La suite prend environ 2 à 4 minutes. Les chiffres plus anciens (330 le 21 décembre) correspondent à des versions antérieures.

## Utilisation

### Exemple 1 : analyse simple (avec le stub)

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

### Exemple 2 : tests générés puis corrigés, avec un exécuteur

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

### Exemple 3 : avec le vrai modèle (Run 1, bf16)

Les mesures du projet utilisent le backend `qwen_run1.py` de B (branche `feature/llm-client`, commit `a6e3907`), qui charge Qwen2.5-Coder-1.5B-Instruct avec l'adaptateur Run 1 fusionné en bf16 :

```python
from llm.backends.qwen_run1 import QwenRun1Backend
from models.llm_client import RealLLMClient

llm = RealLLMClient(QwenRun1Backend())
```

Attention : le backend `qwen_lora` charge le modèle en **4 bits (NF4)** même avec `precision="fp16"`. Ne pas l'utiliser pour les mesures.

### Exemple 4 : analyse de dépôt via MCP

```python
from agents.repo_analyzer import analyze_repository
from agents.llm_client_stub import LLMClientStub

result = analyze_repository("agents/", LLMClientStub())
print(result)
```

## Évaluation

| Script | Rôle |
|---|---|
| `evaluate_quality.py` | Q3 (v1) : 10 fonctions, un bug chacune. Premier essai, gardé tel quel. |
| `evaluate_repair.py` | Q4 : la boucle de correction sur les tests de Q3. |
| `evaluate_ablation.py` | Ablation « contexte complet contre réduit » (`full`, `reduced`, `reduced_doc`) sur la génération de tests, jeu « dev », génération seule. Pré-enregistrée avant le run. |
| `evaluate_final.py` | Mesure finale sur « test » : `evaluate_final(llm, variant)`, une seule fois par variante, empreintes des prompts vérifiées. |
| `cost.py` | Coût et énergie estimés par fonction, avec la formule de A (0,35 $/h, hypothèse non sourcée convenue avec A ; comparer seulement à l'intérieur d'une même session). `python -m agents.cost fichier.json` |
| `hardening.py` | Durcissement contre l'injection indirecte : garde de sortie, protection de la zone de code du prompt, rappel ajouté seulement si le filtre émet un signal. |
| `provenance.py` | Empreintes du code mesuré. `python -m agents.provenance app/docs/data/v2_test.json` dit si le code a changé depuis la mesure. |
| `evaluate_v2.py` | Jeu v2 (`eval_set_v2.py`) : 30 fonctions, 3 bugs chacune, séparé en « dev » (réglage) et « test » (une seule fois). Score de détection, intervalles de confiance, comparaison par paires, bras de contrôle « squelette + correction ». |
| `compare_runs.py` | Compare deux exécutions (par exemple prompt `standard` contre `guided`). |
| `evaluate_e2.py` | E2 de A : contexte complet contre réduit pour les quatre agents, avec score de qualité. Résultats : `app/docs/data/e2/`. |
| `evaluate_context.py` | Vérification des tokens, de la latence et des noms inventés, contexte complet contre réduit (analyse, revue, documentation). |
| `evaluate_bug_detection.py` | Précision, rappel et F1 de la détection de bugs sur 40 codes (résultat nul, `app/docs/data/bug_detection.md`). |
| `results_analysis.py` | Couverture et taux d'échec des tests générés, à partir des fichiers de résultats « test ». |
| `maintainability.py` | Maintenabilité et dette technique (radon) sur tout le dépôt : `docs/resultats/maintenabilite.md`. |
| `advanced_tests.py` | Génère des tests de régression, d'intégration et d'API : `python -m agents.advanced_tests calc.py --output test_calc.py`. Testé avec un modèle factice seulement, sans bac à sable. |

Toutes les mesures se lancent sur Kaggle avec le vrai modèle (GPU). Avant chaque mesure, le modèle doit redonner les réponses de référence de A (7 prompts rejoués dans nos notebooks ; A a validé 10/10 sur les 10 prompts du protocole, sans message système). Le protocole est dans [`app/docs/PREREGISTRATION_AGENTS_V2.md`](../app/docs/PREREGISTRATION_AGENTS_V2.md).

### Résultats de la mesure finale (21 décembre 2026)

20 fonctions jamais utilisées pour régler, 60 bugs, une seule exécution par variante de prompt (commit `44c5a86`, Run 1 en bf16). Détail, intervalles de confiance, coûts et limites : `app/docs/STATUS_AGENTS.md`, section 5.9.

- Prompt standard : score de détection moyen 0,22 (single) et 0,30 (multi) à la génération, 0,38 et 0,35 après la boucle de correction ; le squelette seul corrigé obtient 0,23.
- **Aucune différence démontrée** entre single et multi (p = 0,45), ni entre génération + correction et squelette + correction (p = 0,34 et 0,45) : 20 fonctions ne permettent pas de conclure.
- Le prompt « guided2 » est moins bon que « standard » (0,15 contre 0,22 en single, 0,10 contre 0,30 en multi) : non retenu.
- La cause d'échec la plus fréquente est une valeur attendue fausse (8 échecs sur 12 en single, 7 sur 9 en multi).

## DevOps

Tâche `devops` de `run_pipeline` (langage : `devops`). Le type de fichier est reconnu automatiquement.

| Type | Règles | Exemples |
|---|---|---|
| Dockerfile | DF001 à DF010 | image `latest` ou sans version, pas de `USER`, `ADD`, `curl \| sh`, secret dans `ENV`/`ARG`, pas de `HEALTHCHECK`, `pip` sans version |
| Workflow GitHub Actions | GH001 à GH011 | action non figée, pas de `permissions:`, `pull_request_target`, entrée non fiable dans `run:`, pas de `timeout-minutes`, `continue-on-error` |
| `requirements.txt` | RQ001 à RQ005 | version non figée (y compris `==1.*`), dépendance git sans commit, `--extra-index-url`, index en http |
| Journal CI | LG000 à LG006 | tests en échec, diagnostics Ruff, module manquant, échec d'installation, délai dépassé |

- **Les règles font foi**, le modèle écrit seulement le résumé, qui passe par la garde de sortie. Les constats ne dépendent pas du modèle.
- **Aucune exécution, aucun déploiement** : le plan du groupe écarte le déploiement réel automatisé. L'agent ne construit pas d'image et ne lance rien. Les secrets reconnus sont masqués avant le modèle (voir `SecretFilter` ci-dessous), les valeurs ne sont jamais recopiées dans les messages.
- **Ligne de commande sans modèle**, utilisable dans un workflow : `python -m agents.devops [--fail-on high|medium|low] [--json] FICHIER...` (code de sortie 1 si un problème atteint la gravité demandée, 2 si un fichier est illisible ou d'un type inconnu).
- **Dans le graphe LangGraph :** `graph.py` contient un graphe à un nœud pour la tâche `devops` (`build_devops_graph`), utilisé en mode `multi_agent`. Un fichier DevOps n'est pas du Python : il ne passe pas par l'agent d'analyse. Un seul appel au modèle dans les deux modes.
- **Aide au déploiement** (`deployment_readiness` dans le résultat) : une liste de contrôle avant déploiement (par exemple « Image de base figée », « Exécution sans droits administrateur », « Permissions minimales déclarées »), chaque point valant `ok`, `a_surveiller` (problèmes faibles) ou `a_corriger`, plus les 5 actions prioritaires. `ready` veut dire « aucun problème grave détecté par ces règles », pas « le déploiement est sûr ». **L'agent ne déploie jamais** : il dit ce qu'il faut corriger avant que l'humain décide.
- **Analyse du dépôt par MCP :** `analyze_devops_files(llm, directories=(".",))` (dans `repo_analyzer.py`) lit en lecture seule les `Dockerfile`, les `requirements*.txt` et les workflows `.github/workflows/*.yml`, puis passe chaque fichier par le pipeline (filtre d'injection, masquage des secrets). Le serveur MCP autorise le nom exact `Dockerfile` depuis le 18 décembre, sur demande et avec le code exact de Fati (`ALLOWED_NAMES` dans `safe_fs.py`) ; `Dockerfile.dev` ou `Dockerfile.exe` restent refusés.
- **Résultat pour l'interface** (tâche `devops`) : `kind`, `verdict` (`ok`, `warnings`, `blocking`), `findings` (ligne, gravité, règle, message, recommandation), `deployment_readiness`, `summary`, et au niveau du pipeline `needs_approval`, `approval_reasons`, `metrics`, `trace`.
- **Validation** (`devops_eval_set.py`, `python -m agents.devops_eval_set`) : 56 cas écrits à la main (Dockerfile 19, workflow 19, requirements 10, journaux 8, dont 14 propres ou piégeux) et 4 textes qui ne doivent pas être reconnus. Résultat dans `app/docs/data/devops_eval.json` : 56/56 conformes, précision 1,0, rappel 1,0. **Ce chiffre vérifie que les règles font ce qui est prévu sur des cas connus ; les cas et les règles ont le même auteur, ce n'est pas une précision mesurée sur des fichiers réels.**

## Sécurité

- `SecretFilter` (`security.py`) : masque les mots de passe, clés API, tokens, etc. Il reconnaît des formes précises : valeurs entre guillemets, préfixes connus (`sk-`, `ghp_`, `AKIA`, `Bearer`), et, pour les fichiers de configuration, `ENV` / `ARG` d'un Dockerfile, `NOM=valeur` seul sur la ligne d'un fichier `.env`, `NOM: valeur` en YAML. Les références (`$VAR`, `${{ secrets.X }}`) et le code Python normal ne sont pas touchés. **Limites :** un secret dont le nom ne contient pas password / secret / token / key, une valeur courte (moins de 12 caractères pour les clés et tokens, moins de 16 en YAML), ou la forme `ENV NOM valeur` (sans `=`) ne sont pas masqués.
- `InjectionFilter` (`injection_filter.py`) : bloque les tentatives d'injection de prompt (règles ; 10 attaques sur 10 du jeu de Fati, `injection_cases.json`) ; une phrase seulement citée entre guillemets donne un signal au lieu d'un refus. Il reste contournable par une formulation nouvelle, et `hardening.py` contrôle la sortie du modèle en seconde barrière. Sur 10 nouvelles attaques jamais vues (mesure de Fati), il n'en bloque que 1 : voir `STATUS_AGENTS.md`, section 7.
- `safe_fs.py` : contrôle les accès aux fichiers pour le serveur MCP (chemins résolus, fichiers sensibles exclus, secrets masqués).
- Le code et les résultats sont traités comme des données dans les prompts, jamais comme des instructions.
- `ToolNotAllowedError` : levée si un outil hors liste blanche est demandé (garde-fou : il ne se déclenche pas en usage normal).
- **Validation humaine :** `run_pipeline` renvoie `needs_approval` (booléen) et `approval_reasons` quand il ne faut pas agir sur le résultat sans relecture humaine : `injection_signal` (le filtre a vu une phrase d'attaque citée), `suspicious_output` (la garde de sortie a remplacé une réponse), `devops_blocking` (un fichier DevOps a un problème grave). Chaque cas est ajouté à la trace (journal d'audit). **Le pipeline n'exécute rien lui-même et ne s'arrête pas pour attendre une réponse** : l'exécuteur des tests est fourni par l'appelant, et c'est l'appelant (le backend, puis l'interface) qui doit s'arrêter, afficher « Approuver / Refuser » et journaliser la décision. Côté backend, Fati a branché l'arrêt (HTTP 202) et la route `POST /approvals/{request_id}` (21 décembre, d'après elle ; non testé de bout en bout par nous) ; le panneau d'approbation est dans la branche `frontend-react` (poussée le 21 décembre, pas encore fusionnée dans `main`).
- **Limites :** pas de bac à sable complet. Voir `STATUS_AGENTS.md`.

## LLMOps

- **Prompts versionnés** (`prompts.py`, `PROMPT_VERSION = "v1.8"`). Les prompts du protocole Q3 sont figés par empreinte dans les tests.
- **Journal JSONL** (`logger.py`) : une ligne par étape d'agent dans `logs/agent_traces.jsonl` (agent, version du prompt, tokens, latence, empreinte SHA-256 du code ; jamais le code).

## CI/CD

L'agent DevOps sert aussi de contrôle dans un workflow, sans modèle. Il est **actif dans `agents-ci.yml`** (étape « DevOps checks ») : `python -m agents.devops .github/workflows/agents-ci.yml agents/requirements.txt --github --fail-on high`. Avec `--github`, chaque problème devient une annotation GitHub affichée sur la bonne ligne du fichier ; seuls les problèmes de gravité haute font échouer l'étape. Un test vérifie que notre propre workflow passe ce contrôle.

Le workflow GitHub Actions (`.github/workflows/agents-ci.yml`, Python 3.11) installe `agents/requirements.txt`, puis lance :

- Ruff (linting) ;
- Pytest.

**Revue automatique des pull requests :** assurée par le backend (`Backend/ci/pr_assistant.py`, `.github/workflows/assistant-pr.yml`), qui appelle `run_devops_checks`, `deployment_readiness`, `run_static_checks`, `function_metrics` et `deployment_assistance` de ce module : ne pas changer leurs noms ni leurs formats sans prévenir Fati.

**Statut :** coche verte sur GitHub.
