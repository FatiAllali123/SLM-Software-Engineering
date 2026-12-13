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

**Contrôles statiques** (`static_checks.py`) : complexité cyclomatique, longueur de fonction, nombre de paramètres, imbrication, `print`, `eval`/`exec`, `os.system`, `subprocess` avec `shell=True`, `pickle`/`marshal`, `yaml.load` sans `Loader`, `md5`/`sha1`, `except` nu, valeurs par défaut mutables, secrets écrits en dur.

### Intégration MCP

Le module expose un **serveur MCP** (`mcp_server.py`) avec deux outils en lecture seule :

- `read_file` : lit un fichier du projet (fichiers sensibles exclus, secrets masqués).
- `list_files` : liste les fichiers d'un dossier.

Un **client MCP** (`mcp_client.py`) permet d'appeler ces outils. `analyze_repository()` (`repo_analyzer.py`) analyse un dépôt entier : chaque fichier passe par le même pipeline que le reste (filtres de sécurité compris), et un fichier refusé est listé dans `errors` sans arrêter l'analyse.

## Installation

```bash
pip install -r agents/requirements.txt
```

Les versions sont figées (`langgraph`, `mcp`, `pydantic`, `pytest`). La CI installe aussi `ruff` en version figée.

## Tests

```bash
python -m pytest agents/ -v
ruff check agents/
```

**Résultat attendu (12 décembre 2026) :** 166 tests passent, 1 est ignoré (liens symboliques sous Windows), Ruff sans erreur. La suite prend environ 2 minutes.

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

Toutes les mesures se lancent sur Kaggle avec le vrai modèle (GPU). Avant chaque mesure, le modèle doit redonner les réponses de référence de A (contrôle 7/7). Le protocole est dans [`app/docs/PREREGISTRATION_AGENTS_V2.md`](../app/docs/PREREGISTRATION_AGENTS_V2.md).

## Sécurité

- `SecretFilter` (`security.py`) : masque les mots de passe, clés API, tokens, etc.
- `InjectionFilter` (`injection_filter.py`) : bloque les tentatives d'injection de prompt (règles ; 10 attaques sur 10 du jeu de Fati, `injection_cases.json`) ; une phrase seulement citée entre guillemets donne un signal au lieu d'un refus. Il reste contournable par une formulation nouvelle, et `hardening.py` contrôle la sortie du modèle en seconde barrière.
- `safe_fs.py` : contrôle les accès aux fichiers pour le serveur MCP (chemins résolus, fichiers sensibles exclus, secrets masqués).
- Le code et les résultats sont traités comme des données dans les prompts, jamais comme des instructions.
- `ToolNotAllowedError` : levée si un outil hors liste blanche est demandé (garde-fou : il ne se déclenche pas en usage normal).
- **Limites :** pas de bac à sable complet, pas de validation humaine (`needs_approval` reste à faux). Voir `STATUS_AGENTS.md`.

## LLMOps

- **Prompts versionnés** (`prompts.py`, `PROMPT_VERSION = "v1.6"`). Les prompts du protocole Q3 sont figés par empreinte dans les tests.
- **Journal JSONL** (`logger.py`) : une ligne par étape d'agent dans `logs/agent_traces.jsonl` (agent, version du prompt, tokens, latence, empreinte SHA-256 du code ; jamais le code).

## CI/CD

Le workflow GitHub Actions (`.github/workflows/agents-ci.yml`, Python 3.11) installe `agents/requirements.txt`, puis lance :

- Ruff (linting) ;
- Pytest.

**Statut :** coche verte sur GitHub.
