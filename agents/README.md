
# Agents - Piste 4

Ce module contient les agents intelligents du projet, basés sur **LangGraph** et le module natif **`ast`** de Python. Ils analysent, testent, documentent et révisent du code Python.

## Architecture

Le pipeline peut s'exécuter en deux modes :

- **`single_agent`** : un seul agent exécute la tâche demandée (1 appel au LLM).
- **`multi_agent`** : les 4 agents s'exécutent successivement (analyse → tests → documentation → revue), via un graphe LangGraph (4 appels au LLM).

| Agent | Fichier | Rôle |
|---|---|---|
| Analyse | `analysis.py` | Extrait les fonctions, arguments, numéros de ligne, et détecte les problèmes (docstrings manquantes, fonctions trop longues, `print`). |
| Génération de tests | `test_generation.py` | Génère un squelette `pytest` valide, que le LLM vient compléter. |
| Documentation | `documentation.py` | Génère des docstrings pour les fonctions qui n'en ont pas. |
| Revue | `review.py` | Détecte les mauvaises pratiques et renvoie un verdict (`approve` ou `request_changes`). |

### Intégration MCP

Le module expose un **serveur MCP** (`mcp_server.py`) avec deux outils en lecture seule :

- `read_file` : lit un fichier du projet (fichiers sensibles exclus, secrets masqués).
- `list_files` : liste les fichiers d'un dossier.

Un **client MCP** (`mcp_client.py`) permet aux agents d'appeler ces outils.

Une fonction `analyze_repository()` (`repo_analyzer.py`) utilise MCP pour analyser un dépôt entier.

## Installation

```bash
pip install -r agents/requirements.txt
```

## Tests

Pour lancer les tests unitaires et d'intégration :

```bash
python -m pytest agents/ -v
```

**Résultat attendu :** 52 tests passent, 1 est ignoré (test des liens symboliques sous Windows).

## Utilisation

### Exemple 1 : Analyse simple (avec le stub)

```python
from agents.pipeline import run_pipeline
from agents.llm_client_stub import LLMClientStub

llm = LLMClientStub()

result = run_pipeline(
    task="analyze",
    code="def add(a, b): return a + b",
    language="python",
    mode="single_agent",
    llm=llm
)

print(result["result"])
```

### Exemple 2 : Analyse avec le vrai modèle (Qwen)

```python
from models.factory import get_llm_client
from agents.pipeline import run_pipeline

llm = get_llm_client(
    backend_type="qwen_lora",
    adapters={"run1": "finetuning/adapters"},
    active="run1",
    precision="fp16"
)

result = run_pipeline(
    task="review",
    code="def bad(): print('hello')",
    language="python",
    mode="single_agent",
    llm=llm
)

print(result["result"])
```

### Exemple 3 : Analyse de dépôt via MCP

```python
from agents.repo_analyzer import analyze_repository
from agents.llm_client_stub import LLMClientStub

llm = LLMClientStub()

result = analyze_repository("agents/", llm)

print(result)
```

## Sécurité

- `SecretFilter` (`security.py`) : masque les mots de passe, clés API, tokens, etc.
- `InjectionFilter` (`injection_filter.py`) : bloque les tentatives d'injection de prompt.
- `safe_fs.py` : contrôle les accès aux fichiers pour le serveur MCP (chemins résolus, fichiers sensibles exclus, secrets masqués).
- `ToolNotAllowedError` : levée si un outil hors liste blanche est demandé.

## LLMOps

- **Prompts versionnés** (`prompts.py`, `PROMPT_VERSION = "v1.0"`).
- **Logger JSONL** (`logger.py`) : trace chaque étape des agents dans `logs/agent_traces.jsonl`.
- **Retry** : si le LLM renvoie un JSON invalide, une deuxième tentative est faite.

## CI/CD

Le workflow GitHub Actions (`.github/workflows/agents-ci.yml`) lance automatiquement :

- Ruff (linting).
- Pytest (52 tests).

**Statut :** ✅ (coche verte sur GitHub).
