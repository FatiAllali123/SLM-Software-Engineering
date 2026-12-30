# Contrat d'API de Lumen (v1.7)

Ce document est l'accord entre les parties du projet : il dit **quoi envoyer** au backend et **ce qu'il répond**.
Il décrit l'état final du code, sur la branche `main`.

**Responsable :** Fatima-Ezzahra (rôle C, backend et sécurité). Pour installer et lancer le serveur, voir le
[README du backend](../Backend/README.md).

## 1. À qui sert ce document

| Partie | Dossier | Sections utiles |
|---|---|---|
| Interface web (C) | `frontend/` | 3 à 8 |
| Backend (C) | `Backend/` | Toutes |
| Service du modèle (B) | `models/`, `llm/` | 9 |
| Agents (D) | `agents/` | 10 et 11 |
| Fine-tuning (A) | `finetuning/` | Fournit l'adaptateur chargé par le service du modèle (section 9) |

## 2. Schéma général

```mermaid
flowchart LR
    F[Frontend] -->|JSON| B[Backend]
    B -->|run_pipeline| A[Agents]
    A -->|generate| M[Modèle]
    B -->|code Python| S[Bac à sable Docker]
```

Le frontend parle seulement au backend. Les agents et le modèle ne sont jamais appelés directement.

## 3. Les routes

| Méthode | Route | Rôle | Utilise les agents |
|---|---|---|---|
| `GET` | `/health` | Vérifier que le serveur répond | Non |
| `POST` | `/analyze` | Trouver des bugs, des failles et des problèmes de qualité | Oui |
| `POST` | `/generate-tests` | Générer des tests unitaires | Oui |
| `POST` | `/review` | Faire une revue de code | Oui |
| `POST` | `/devops` | Contrôler un fichier DevOps, sans rien exécuter | Oui |
| `POST` | `/execute` | Exécuter du code Python dans le bac à sable | Non |
| `POST` | `/approvals/{request_id}` | Approuver ou refuser un résultat en attente | Non |
| `GET` | `/monitoring/summary` | Lire les données de supervision | Non |

Si le serveur est lancé avec une clé d'API, toutes ces routes sauf `/health` exigent l'en-tête `X-API-Key`.

## 4. Les requêtes

### `/analyze`, `/generate-tests` et `/review`

```json
{
  "code": "def add(a, b):\n    return a + b",
  "language": "python",
  "mode": "single_agent"
}
```

| Champ | Obligatoire | Valeurs | Défaut |
|---|---|---|---|
| `code` | Oui | Code source, non vide, 50 Ko au maximum | |
| `language` | Non | `python` | `python` |
| `mode` | Non | `single_agent` ou `multi_agent` (section 11) | `single_agent` |

### `/devops`

```json
{
  "code": "FROM python:3.11-slim\nRUN pip install flask\n",
  "language": "devops",
  "mode": "single_agent"
}
```

`code` contient le texte d'un Dockerfile, d'un workflow GitHub Actions, d'un `requirements.txt` ou d'un journal de CI.
`language` vaut toujours `devops`, qui est aussi la valeur par défaut. Cette valeur est refusée par les autres routes.

### `/execute`

```json
{
  "code": "print('bonjour')",
  "language": "python",
  "timeout_s": 5
}
```

`timeout_s` est facultatif : c'est un nombre entier de 1 à 10 secondes (défaut : 10).

### `/approvals/{request_id}`

```json
{"approved": true}
```

`request_id` est l'identifiant reçu dans la réponse 202 (section 5.3). `true` approuve, `false` refuse.

## 5. Les réponses

Toutes les routes `POST` répondent avec la même **enveloppe**, en cas de succès comme d'erreur :

```json
{
  "request_id": "a1b2c3d4e5f6",
  "status": "ok",
  "task": "analyze",
  "result": {"issues": [], "summary": "Aucun problème trouvé."},
  "metrics": {
    "model": "Qwen/Qwen2.5-Coder-1.5B-Instruct",
    "precision": "fp32",
    "input_tokens": 120,
    "output_tokens": 45,
    "latency_ms": 17800,
    "llm_calls": 1,
    "mode": "single_agent"
  },
  "error": null
}
```

| Champ | Contenu |
|---|---|
| `request_id` | Identifiant unique, aussi écrit dans le journal d'audit et dans l'en-tête `X-Request-ID` |
| `status` | `ok`, `error`, `blocked` (refus de sécurité) ou `needs_approval` (validation humaine demandée) |
| `task` | `analyze`, `generate_tests`, `review`, `devops` ou `execute` |
| `result` | Résultat de la tâche (section 5.1) ; `null` en cas d'erreur ou de refus |
| `metrics` | Mesures du modèle ; `null` si la réponse ne vient pas des agents |
| `error` | `null` si tout va bien, sinon un code et un message (section 6) |
| `approval` | Présent seulement dans une réponse 202 (section 5.3) |

Les deux routes `GET` ont leur propre format (section 5.2).

### 5.1 Contenu de `result`

**`/analyze`**

```json
{
  "issues": [
    {"line": 2, "severity": "low", "category": "quality", "message": "La fonction n'a pas de docstring."}
  ],
  "summary": "1 problème mineur."
}
```

- `severity` : `low`, `medium` ou `high`.
- `category` : `bug`, `vulnerability`, `quality` ou `style`.
- `line` : numéro de ligne, ou `null` si aucune ligne précise n'est concernée.

**`/generate-tests`**

```json
{
  "tests": "def test_add():\n    assert add(1, 2) == 3\n",
  "test_count": 1,
  "summary": "Tests générés."
}
```

**`/review`**

```json
{
  "findings": [
    {"line": 1, "severity": "low", "message": "Nom de fonction peu explicite."}
  ],
  "verdict": "approve_with_comments",
  "summary": "Code correct, quelques remarques."
}
```

`verdict` : `approve`, `approve_with_comments` ou `request_changes`.

**Code Python invalide.** `/analyze` et `/review` répondent 200 et signalent l'erreur de syntaxe comme un problème
grave. `/generate-tests` répond 400 (`INVALID_INPUT`), car il est impossible de tester ce code.

**`/devops`**

```json
{
  "kind": "dockerfile",
  "verdict": "warnings",
  "findings": [
    {
      "line": 1,
      "severity": "medium",
      "category": "reliability",
      "rule": "DF001",
      "message": "Image de base sans version précise : python:latest.",
      "recommendation": "Fixer une version précise de l'image."
    }
  ],
  "summary": "L'image n'est pas reproductible.",
  "stats": null,
  "deployment_readiness": {
    "ready": true,
    "reason": "Aucun problème grave détecté par ces règles.",
    "checklist": [
      {"item": "Image de base figée (version ou empreinte)", "status": "a_corriger", "rules": ["DF001"]}
    ],
    "next_steps": [
      {"rule": "DF001", "severity": "medium", "occurrences": 1, "action": "Fixer une version précise de l'image."}
    ]
  }
}
```

- `kind` : `dockerfile`, `workflow`, `requirements` ou `ci_log`.
- `verdict` : `ok`, `warnings` (au moins un problème moyen) ou `blocking` (au moins un problème grave).
- `checklist[].status` : `ok`, `a_surveiller` ou `a_corriger`.
- `stats` : chiffres tirés d'un journal de CI, sinon `null`.
- `deployment_readiness` contient aussi des corrections proposées (`suggested_fixes`, `suggested_patch`) et un plan de
  déploiement (`deployment_plan`). Rien n'est appliqué automatiquement.

Les problèmes et le verdict viennent de règles fixes. Le modèle n'écrit que `summary`.

**`/execute`**

```json
{
  "stdout": "bonjour\n",
  "stderr": "",
  "exit_code": 0,
  "timed_out": false,
  "duration_ms": 120
}
```

- Un programme trop long n'est pas une erreur du serveur : la réponse est `ok`, avec `timed_out: true` et
  `exit_code: null`.
- `stdout` et `stderr` sont limités à 10 000 caractères et les secrets y sont masqués.

### 5.2 Réponses des routes `GET`

**`/health`**

```json
{"status": "ok", "version": "1.0", "llm_backend": "stub"}
```

`version` est la version du serveur ; elle est différente de la version de ce contrat.

**`/monitoring/summary`**

| Champ | Contenu |
|---|---|
| `generated_at` | Date de la réponse |
| `audit` | Nombre d'appels par tâche, décision et jour ; principales raisons de refus |
| `approvals` | Nombre de validations par état |
| `performance` | Latence, tokens et appels au modèle ; 10 dernières trajectoires d'agents |
| `versions` | Versions du contrat, du modèle, des prompts, de l'adaptateur et des jeux de données |
| `evaluations` | Résumés des jeux d'attaques de `docs/resultats/` |

Cette route ne renvoie jamais de code ni de texte du modèle.

### 5.3 Validation humaine (réponse 202)

Quand un résultat présente un risque, la réponse a le code HTTP **202** et contient un champ `approval` :

```json
{
  "request_id": "a1b2c3d4e5f6",
  "status": "needs_approval",
  "task": "generate_tests",
  "result": {"tests": "...", "test_count": 1, "summary": "Tests générés."},
  "metrics": {"...": "..."},
  "error": null,
  "approval": {
    "state": "pending",
    "reasons": ["injection_signal"],
    "decision_url": "/approvals/a1b2c3d4e5f6"
  }
}
```

| Raison | Signification |
|---|---|
| `injection_signal` | Le code envoyé cite une phrase d'attaque |
| `suspicious_output` | La réponse du modèle a été jugée suspecte et écartée |
| `devops_blocking` | Un problème grave a été trouvé dans le fichier DevOps |
| `unsafe_generated_code` | Le code généré contient une instruction dangereuse |
| `vulnerable_generated_code` | Le code généré contient une faille probable, repérée par Bandit |

Effet de la décision envoyée à `/approvals/{request_id}` :

| Décision | Tests générés | Autres tâches |
|---|---|---|
| Approuver | Les tests sont exécutés dans le bac à sable ; `state` vaut `executed` et le résultat est dans `execution` | L'avertissement est noté comme lu ; `state` vaut `approved` |
| Refuser | Rien n'est exécuté ; `state` vaut `rejected` | `state` vaut `rejected` |

Une demande ne reçoit qu'une seule décision et expire après 15 minutes.

## 6. Les erreurs

```json
{
  "request_id": "a1b2c3d4e5f6",
  "status": "error",
  "task": "analyze",
  "result": null,
  "metrics": null,
  "error": {"code": "CODE_TOO_LARGE", "message": "Le code dépasse 50 Ko."}
}
```

| Code | HTTP | Statut | Sens |
|---|---|---|---|
| `INVALID_INPUT` | 400 | `error` | Champ manquant, valeur refusée, code vide ou délai trop long |
| `UNSUPPORTED_LANGUAGE` | 400 | `error` | Langage autre que Python |
| `UNAUTHORIZED` | 401 | `blocked` | Clé d'API absente ou invalide |
| `TOOL_NOT_ALLOWED` | 403 | `blocked` | Un agent a demandé un outil interdit |
| `PROMPT_INJECTION_DETECTED` | 403 | `blocked` | Tentative de manipulation du modèle |
| `APPROVAL_NOT_FOUND` | 404 | `error` | Aucune validation pour cet identifiant |
| `APPROVAL_ALREADY_DECIDED` | 409 | `error` | Une décision a déjà été prise |
| `APPROVAL_EXPIRED` | 410 | `error` | Délai de décision dépassé : relancer la demande |
| `CODE_TOO_LARGE` | 413 | `error` | Code de plus de 50 Ko |
| `RATE_LIMITED` | 429 | `blocked` | Trop de requêtes ; l'en-tête `Retry-After` indique 60 secondes |
| `INTERNAL_ERROR` | 500 | `error` | Erreur inattendue |
| `SANDBOX_ERROR` | 500 | `error` | Le bac à sable n'a pas pu démarrer |
| `MODEL_ERROR` | 502 | `error` | Le modèle n'est pas disponible ou n'a pas répondu |

Les messages ne recopient jamais les données envoyées et ne montrent jamais de détail technique interne.

## 7. Règles de sécurité

1. Les secrets détectés sont remplacés par `[SECRET_MASQUÉ]` avant l'envoi au modèle, puis dans la réponse. La
   requête n'est pas refusée pour autant.
2. La taille, le langage et le format sont contrôlés.
3. Tout code est exécuté dans le bac à sable, jamais dans le serveur.
4. Les agents n'utilisent que les outils de la liste blanche (section 8). Aucun ne peut écrire un fichier, lancer une
   commande système ou faire un `git push`.
5. Le code généré est analysé avant d'être envoyé au client.
6. Chaque appel à une route `POST` est écrit dans le journal d'audit, même s'il est refusé. Seule l'empreinte du code
   est gardée.

Le code envoyé à `/execute` est exécuté tel quel, car le modifier changerait son comportement. Seule sa sortie est
filtrée. Le détail se trouve dans [`securite.md`](securite.md).

## 8. Limites et réglages

| Paramètre | Valeur par défaut | Variable |
|---|---|---|
| Taille du code reçu | 50 Ko | |
| Durée d'exécution | 10 secondes | |
| Mémoire du bac à sable | 256 Mo | |
| Réseau du bac à sable | Aucun | |
| Outils des agents | `analyze_code`, `generate_tests`, `review_code`, `execute_code`, `devops_check` | |
| Modèle | `stub` (faux modèle) ; `auto` pour le vrai | `LLM_BACKEND` |
| Sites autorisés (CORS) | `http://localhost:5173` | `CORS_ORIGINS` |
| Clé d'API | Aucune | `API_KEY` |
| Requêtes par minute et par client | 60 | `RATE_LIMIT_PER_MINUTE` |
| Durée de vie d'une validation | 15 minutes | `APPROVAL_TTL_MINUTES` |
| Corrections automatiques des tests générés | 0 (désactivé), 3 au maximum | `TEST_REPAIR_ROUNDS` |

La liste des outils est définie dans `agents/pipeline.py`, les autres limites dans `Backend/app/config.py`.

## 9. Service du modèle

Les agents parlent au modèle seulement par la méthode `generate`. On peut ainsi changer de modèle sans modifier le
reste.

```python
@dataclass
class LLMResponse:
    text: str            # texte généré
    input_tokens: int    # taille du prompt
    output_tokens: int   # taille de la réponse
    latency_ms: int      # durée de l'appel
    model: str           # nom du modèle, ou "stub"
    precision: str       # par exemple "fp32", "bf16" ou "nf4" ; "none" pour le faux modèle


class LLMClient(Protocol):
    def generate(self, prompt: str, max_new_tokens: int = 512, temperature: float = 0.0) -> LLMResponse: ...
```

- `get_llm_client()`, dans `models/factory.py`, crée le client selon `LLM_BACKEND`.
- `StubLLMClient` donne une réponse fictive immédiate, pour le développement et les tests.
- `RealLLMClient` utilise le vrai modèle.
- En cas d'échec, `generate` lève une exception, que le backend transforme en `MODEL_ERROR`.

## 10. Agents

Le backend appelle une seule fonction, dans `agents/pipeline.py` :

```python
def run_pipeline(
    task: str,       # "analyze", "generate_tests", "review" ou "devops"
    code: str,       # code dont les secrets sont déjà masqués
    language: str,   # "python" ou "devops"
    mode: str,       # "single_agent" ou "multi_agent"
    llm: LLMClient,
    context_mode: str = "full",
    repair_rounds: int = 0,
    runner: Runner | None = None,
    prompt_variant: str = "standard",
) -> dict: ...
```

Le backend remplit les cinq premiers paramètres. Il ajoute `repair_rounds` et `runner` quand la correction automatique
des tests est activée. `context_mode` et `prompt_variant` servent aux expériences.

La fonction renvoie :

```python
{
    "result": {...},              # format de la section 5.1
    "metrics": {"input_tokens": 120, "output_tokens": 45, "latency_ms": 830, "llm_calls": 1},
    "trace": [                    # une ligne par étape
        {"agent": "code_analysis", "step": "analyze", "input_tokens": 120, "output_tokens": 45, "latency_ms": 830}
    ],
    "needs_approval": False,
    "approval_reasons": [],
}
```

- Le backend vérifie le format de `result` ; un format faux donne `INTERNAL_ERROR`.
- Les exceptions des agents deviennent des erreurs de l'API : `ToolNotAllowedError` donne `TOOL_NOT_ALLOWED`,
  `PromptInjectionError` donne `PROMPT_INJECTION_DETECTED` et `AgentInvalidInputError` donne `INVALID_INPUT`.
- Les agents n'exécutent jamais de code eux-mêmes. L'exécuteur isolé leur est fourni par le backend.

## 11. Le champ `mode`

| Valeur | Comportement |
|---|---|
| `single_agent` | Un seul agent traite la demande |
| `multi_agent` | LangGraph enchaîne plusieurs agents : l'analyse d'abord, puis les tests ou la revue |

Pour `/analyze` et `/devops`, un seul agent intervient dans les deux cas. Ce champ a servi à comparer les deux
approches sur les mêmes tâches (question de recherche Q3).

## 12. Journal des changements

| Version | Date | Changement |
|---|---|---|
| 1.0 | 18/11/2026 | Première version |
| 1.1 | 18/12/2026 | Route `/devops`, erreur `PROMPT_INJECTION_DETECTED` |
| 1.2 | 21/12/2026 | Validation humaine : réponse 202, route `/approvals`, erreurs `APPROVAL_*` |
| 1.3 | 28/12/2026 | Raison `unsafe_generated_code` |
| 1.4 | 29/12/2026 | Clé d'API, limite de débit, expiration des validations |
| 1.5 | 29/12/2026 | Correction automatique des tests (`TEST_REPAIR_ROUNDS`) |
| 1.6 | 29/12/2026 | Route `/monitoring/summary` |
| 1.7 | 29/12/2026 | Raison `vulnerable_generated_code` |

Le 30/12/2026, ce document a été relu et simplifié pour décrire l'état final du code. L'API n'a pas changé.
