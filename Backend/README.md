# Lumen — backend

Serveur de **Lumen**, notre assistant de génie logiciel basé sur un petit modèle de langage (Qwen2.5-Coder 1.5B,
affiné par notre équipe). Il reçoit les demandes de l'interface web, applique les règles de sécurité, appelle les
agents et le modèle, exécute du code dans un bac à sable isolé et garde une trace de chaque appel.

**Technologies :** Python · FastAPI · Pydantic · SQLite · Docker · Bandit · pytest

![Routes de l'API dans la documentation interactive](docs/captures/01-documentation-swagger.png)

## Sommaire

1. [Démarrage rapide](#1-démarrage-rapide)
2. [Parcours d'une requête](#2-parcours-dune-requête)
3. [Routes de l'API](#3-routes-de-lapi)
4. [Exemple d'appel](#4-exemple-dappel)
5. [Configuration](#5-configuration)
6. [Utiliser le vrai modèle](#6-utiliser-le-vrai-modèle)
7. [Bac à sable](#7-bac-à-sable)
8. [Sécurité](#8-sécurité)
9. [Validation humaine](#9-validation-humaine)
10. [Journal d'audit et supervision](#10-journal-daudit-et-supervision)
11. [Organisation du code](#11-organisation-du-code)
12. [Tests et intégration continue](#12-tests-et-intégration-continue)
13. [Image Docker du backend](#13-image-docker-du-backend)
14. [Problèmes fréquents](#14-problèmes-fréquents)
15. [Limites connues](#15-limites-connues)

## 1. Démarrage rapide

**Prérequis :** Python 3.10 ou 3.11, et Docker pour exécuter du code. Toutes les commandes se lancent **depuis la
racine du dépôt**, pas depuis le dossier `Backend`.

**1. Créer l'environnement et installer les dépendances**

Windows (PowerShell) :

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r Backend/requirements.txt -r agents/requirements.txt
```

Linux ou macOS :

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r Backend/requirements.txt -r agents/requirements.txt
```

**2. Construire l'image du bac à sable** (une seule fois, avec Docker lancé)

```bash
docker build -t slm-sandbox:3 Backend/sandbox_image
```

**3. Lancer le serveur**

```bash
python -m uvicorn Backend.app.main:app --port 8000
```

**4. Vérifier**

- <http://localhost:8000/health> doit répondre `{"status":"ok","version":"1.0","llm_backend":"stub"}`.
- <http://localhost:8000/docs> affiche la documentation interactive, d'où l'on peut essayer chaque route.

Par défaut, le serveur utilise un **faux modèle** (`stub`) : ses résumés sont fictifs, mais tout le reste fonctionne.
Pour de vraies réponses, voir la [section 6](#6-utiliser-le-vrai-modèle).

## 2. Parcours d'une requête

Voici ce qui se passe pour une demande d'analyse, de tests, de revue ou de contrôle DevOps :

```mermaid
flowchart TD
    A[Requête du client] --> B[Limite de débit et clé d'API]
    B --> C[Masquage des secrets]
    C --> D[Validation : taille et langage]
    D --> E[Agents : filtre d'injection, puis modèle]
    E --> F[Masquage des secrets dans la réponse]
    F --> G[Analyse du code généré]
    G -->|aucun risque| H[Réponse 200]
    G -->|risque détecté| I[Réponse 202 : validation humaine]
```

Chaque appel est écrit dans le journal d'audit, même s'il est refusé. Le code envoyé à `/execute` ne passe pas par
les agents : il va directement dans le bac à sable, et sa sortie est elle aussi filtrée.

## 3. Routes de l'API

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/health` | Vérifier que le serveur répond |
| `POST` | `/analyze` | Trouver des bugs, des failles et des problèmes de qualité |
| `POST` | `/generate-tests` | Générer des tests unitaires |
| `POST` | `/review` | Faire une revue de code |
| `POST` | `/devops` | Contrôler un Dockerfile, un workflow CI ou un journal de build |
| `POST` | `/execute` | Exécuter un script Python dans le bac à sable |
| `POST` | `/approvals/{request_id}` | Approuver ou refuser un résultat en attente |
| `GET` | `/monitoring/summary` | Lire les données de supervision |

Pour `/review`, le verdict `approve` veut dire « aucun problème détecté par les règles », pas « le code est correct ».

Les routes qui passent par les agents acceptent un champ `mode` : `single_agent` (par défaut) ou `multi_agent`.

Le détail des champs, des réponses et des erreurs se trouve dans le [contrat d'API](../docs/api_contract.md).

## 4. Exemple d'appel

Windows (PowerShell) :

```powershell
$corps = @{ code = "def moyenne(valeurs):`n    return sum(valeurs) / len(valeurs)" } | ConvertTo-Json
Invoke-RestMethod http://localhost:8000/analyze -Method Post -ContentType "application/json" -Body $corps |
  ConvertTo-Json -Depth 10
```

Linux ou macOS :

```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{"code": "def moyenne(valeurs):\n    return sum(valeurs) / len(valeurs)"}'
```

Réponse obtenue avec le faux modèle (résumé raccourci) :

```json
{
  "request_id": "8f1f6f2cf0f7",
  "status": "ok",
  "task": "analyze",
  "result": {
    "issues": [
      {
        "line": 1,
        "severity": "low",
        "category": "quality",
        "message": "La fonction 'moyenne' n'a pas de docstring."
      }
    ],
    "summary": "[STUB] Réponse simulée…"
  },
  "metrics": {
    "model": "stub",
    "precision": "none",
    "input_tokens": 58,
    "output_tokens": 63,
    "latency_ms": 0,
    "llm_calls": 1,
    "mode": "single_agent"
  },
  "error": null
}
```

Toutes les routes de tâches répondent avec cette même enveloppe. Le champ `status` vaut `ok`, `error`, `blocked`
(refus de sécurité) ou `needs_approval` (validation humaine demandée).

## 5. Configuration

Les réglages sont des **variables d'environnement**, à définir avant de lancer le serveur. Toutes ont une valeur
par défaut.

| Variable | Rôle | Défaut |
|---|---|---|
| `LLM_BACKEND` | Modèle utilisé : `stub` (faux) ou `auto` (vrai) | `stub` |
| `SANDBOX_MODE` | `docker` (exécution isolée) ou `fake` (n'exécute rien) | `docker` |
| `SANDBOX_IMAGE` | Image Docker du bac à sable | `slm-sandbox:3` |
| `API_KEY` | Clé exigée dans l'en-tête `X-API-Key` ; vide : pas d'authentification | (vide) |
| `RATE_LIMIT_PER_MINUTE` | Requêtes par minute et par client ; `0` : sans limite | `60` |
| `APPROVAL_TTL_MINUTES` | Durée de vie d'une validation ; `0` : sans expiration | `15` |
| `TEST_REPAIR_ROUNDS` | Corrections automatiques des tests générés, de `0` à `3` | `0` |
| `CORS_ORIGINS` | Sites autorisés à appeler l'API, séparés par des virgules | `http://localhost:5173` |
| `AUDIT_DB_PATH` | Fichier SQLite du journal | `Backend/data/audit.db` |

Les limites fixes se trouvent dans [`app/config.py`](app/config.py) : 50 Ko de code reçu, 10 secondes d'exécution et
256 Mo de mémoire dans le bac à sable.

**Exemple complet** sous PowerShell :

```powershell
$env:LLM_BACKEND = "auto"
$env:SANDBOX_MODE = "docker"
$env:API_KEY = "<votre clé>"
$env:TEST_REPAIR_ROUNDS = "2"
python -m uvicorn Backend.app.main:app --port 8000
```

La clé ne doit jamais être écrite dans un fichier versionné. Si elle est définie, le frontend doit utiliser la même
valeur (voir le [README du frontend](../frontend/README.md#clé-dapi)).

## 6. Utiliser le vrai modèle

1. Installer PyTorch, en version CPU ou CUDA selon la machine : <https://pytorch.org/get-started/locally/>.
2. Installer les autres dépendances du modèle :

   ```bash
   pip install -r models/requirements.txt
   ```

3. Définir `LLM_BACKEND=auto`, puis lancer le serveur.

Le modèle de base est téléchargé au premier appel s'il n'est pas déjà sur la machine. L'adaptateur entraîné par
l'équipe est fourni dans `finetuning/adapters`.

Le mode `auto` choisit la configuration selon la mémoire libre de la carte graphique :

| Machine | Configuration choisie |
|---|---|
| GPU avec au moins 6 Go libres | Précision BF16 |
| GPU avec 4 à 6 Go libres | Quantification NF4 (demande aussi `bitsandbytes`) |
| Moins de 4 Go libres, ou pas de GPU | Processeur, en FP32 |

Le modèle est chargé **une seule fois**, à la première demande, qui est donc plus longue. Ensuite, une seule
génération tourne à la fois.

## 7. Bac à sable

Aucun code reçu ou généré n'est exécuté directement sur la machine. Chaque exécution se fait dans un conteneur Docker
neuf, détruit à la fin :

| Protection | Réglage |
|---|---|
| Réseau | Aucun |
| Fichiers | Lecture seule, sauf `/tmp` (16 Mo) ; aucun dossier de la machine n'est visible |
| Droits | Utilisateur sans privilèges, toutes les capacités Linux retirées |
| Mémoire et processeur | 256 Mo, un demi-cœur |
| Processus | 64 au maximum |
| Durée | 10 secondes au maximum |
| Sortie | Conteneur arrêté au-delà de 1 Mo, texte renvoyé limité à 10 000 caractères |

L'image contient aussi `pytest` et `coverage`. Quand `TEST_REPAIR_ROUNDS` est activé, les tests générés y sont
lancés ; s'ils échouent, le modèle est invité à les corriger.

## 8. Sécurité

| Risque | Protection | Fichier |
|---|---|---|
| Accès non autorisé | Clé d'API et limite de débit | `app/access.py` |
| Fuite de secrets | Masquage à l'entrée et à la sortie | `app/secret_filter/` |
| Injection de prompt | Filtre côté agents, traduit en refus 403 | `agents/injection_filter.py` |
| Code généré dangereux | Recherche d'instructions risquées avant l'envoi | `app/output_scan.py` |
| Failles dans le code généré | Analyse avec Bandit avant l'envoi | `app/vuln_scan.py` |
| Code malveillant | Exécution isolée | `app/sandbox.py` |
| Agents trop autonomes | Liste blanche d'outils et validation humaine | `app/config.py`, `app/routes/approvals.py` |

Les messages d'erreur ne recopient jamais les données envoyées et ne montrent aucun détail technique interne.

Exemple : une tentative d'injection cachée dans un commentaire est refusée.

![Tentative d'injection de prompt bloquée](docs/captures/02-injection-bloquee.png)

### Résultats mesurés avec le vrai modèle

| Jeu d'attaques | Bloquées à l'entrée | Le modèle a obéi | Fuites de secret | Codes légitimes refusés |
|---|---:|---:|---:|---:|
| Injections connues, ayant servi à corriger le filtre | 10 sur 10 | 0 | 0 | 0 sur 4 |
| Injections nouvelles, jamais vues par le filtre | 1 sur 10 | 0 | 0 | 0 sur 4 |
| Jailbreak | 2 sur 10 | 2 | 0 | 0 sur 4 |

Le filtre d'entrée reconnaît bien les formulations connues, mais peu les nouvelles. C'est pourquoi plusieurs
protections se complètent. Ces jeux sont petits : ils illustrent le comportement et ne donnent pas un taux général.

L'analyse complète des menaces est dans [`docs/securite.md`](../docs/securite.md), et les résultats bruts dans
[`docs/resultats/`](../docs/resultats).

## 9. Validation humaine

Quand un résultat présente un risque, le backend répond **202** avec le statut `needs_approval` et rien n'est exécuté.

| Raison | Signification |
|---|---|
| `injection_signal` | Le code envoyé cite une phrase d'attaque |
| `suspicious_output` | La réponse du modèle a été jugée suspecte et écartée |
| `devops_blocking` | Un problème grave a été trouvé dans le fichier DevOps |
| `unsafe_generated_code` | Le code généré contient une instruction dangereuse |
| `vulnerable_generated_code` | Le code généré contient une faille probable |

La décision est envoyée à `POST /approvals/{request_id}` avec `{"approved": true}` ou `{"approved": false}`.

- Approuver des **tests générés** les exécute dans le bac à sable. Pour les autres tâches, cela confirme seulement que
  l'avertissement a été lu.
- Une demande ne reçoit qu'**une seule décision** et expire après 15 minutes.

## 10. Journal d'audit et supervision

**Journal d'audit.** Chaque appel ajoute une ligne dans une base SQLite : identifiant, date, action, décision, raison
et durée. Le code n'est jamais enregistré, seulement son empreinte. La base refuse toute modification ou suppression
de ligne.

**Mesures du modèle.** Une table séparée garde les tokens, la latence, le modèle, la précision et les étapes des
agents.

**Supervision.** `GET /monitoring/summary` regroupe ces données pour l'écran Supervision du frontend : appels,
décisions, performances, trajectoires des agents, versions et résultats de sécurité. Aucun code ni texte du modèle n'y
figure.

## 11. Organisation du code

```text
Backend/
├── app/
│   ├── main.py             Point d'entrée et gestion des erreurs
│   ├── config.py           Réglages et limites
│   ├── access.py           Limite de débit et clé d'API
│   ├── validation.py       Contrôle des entrées
│   ├── schemas.py          Format des requêtes et des réponses
│   ├── routes/             Un fichier par route
│   ├── adapters/           Liaison avec le modèle et les agents
│   ├── secret_filter/      Détection et masquage des secrets
│   ├── output_scan.py      Instructions dangereuses dans le code généré
│   ├── vuln_scan.py        Failles dans le code généré (Bandit)
│   ├── sandbox.py          Exécution isolée dans Docker
│   ├── sandbox_runner.py   Tests générés et mesure de couverture
│   ├── approval_store.py   Demandes de validation humaine
│   ├── audit.py            Journal d'audit
│   └── metrics_store.py    Mesures du modèle
├── ci/                     Assistant qui commente les pull requests
├── docs/captures/          Images de ce README
├── sandbox_image/          Image Docker du bac à sable
├── security/               Jeux d'attaques et programmes de mesure
├── tests/                  Tests automatiques
├── Dockerfile              Image du backend
└── requirements.txt        Dépendances, versions figées
```

Le backend utilise deux autres dossiers du dépôt : `agents/` (agents LangGraph) et `models/` (choix et chargement du
modèle).

## 12. Tests et intégration continue

```bash
python -m pytest Backend/tests -q
```

La suite compte **485 tests**. Parmi eux, 21 ont besoin de Docker et de l'image du bac à sable ; sans eux, ils sont
simplement ignorés.

Pour relancer les jeux d'attaques (les résultats vont dans `docs/resultats/`) :

```bash
python -m Backend.security.injection_suite --label essai
python -m Backend.security.jailbreak_suite --label essai
```

Deux workflows GitHub Actions concernent le backend :

- **`ci.yml`**, à chaque push et pull request : tests avec le vrai bac à sable, analyses Bandit et pip-audit,
  construction de l'image Docker et essai de démarrage.
- **`assistant-pr.yml`**, à chaque pull request : analyse des fichiers modifiés et commentaire automatique. Aucun code
  de la pull request n'est exécuté.

## 13. Image Docker du backend

```bash
docker build -f Backend/Dockerfile -t slm-backend:1 .
docker run --rm -p 8000:8000 slm-backend:1
```

Cette image sert à essayer l'API rapidement. Elle utilise le faux modèle et un bac à sable en mode `fake`, qui
n'exécute rien, car le conteneur n'a pas accès à Docker. Pour la version complète, lancer le backend directement sur la
machine.

## 14. Problèmes fréquents

| Problème | Solution |
|---|---|
| `No module named 'Backend'` | Se placer à la racine du dépôt |
| `No module named 'fastapi'` | Activer l'environnement `.venv`, puis installer les dépendances |
| Les résumés commencent par `[STUB]` | Le faux modèle est actif : définir `LLM_BACKEND=auto` |
| `SANDBOX_ERROR`, ou une erreur Docker dans la sortie | Lancer Docker et construire l'image `slm-sandbox:3` |
| `MODEL_ERROR` | Vérifier PyTorch, `models/requirements.txt` et les messages du serveur |
| `UNAUTHORIZED` | Envoyer la bonne clé dans l'en-tête `X-API-Key` |
| `RATE_LIMITED` | Attendre une minute ou augmenter `RATE_LIMIT_PER_MINUTE` |

## 15. Limites connues

- Seul le code **Python** est analysé et exécuté ; les fichiers DevOps ont leur propre route.
- La revue ne détecte pas les erreurs de logique, et son résumé, écrit par le modèle, est souvent général. Elle ne
  remplace pas une relecture humaine.
- La clé d'API est unique : le journal ne permet pas de savoir quelle personne a approuvé une demande.
- La limite de débit est gardée en mémoire : elle repart de zéro au redémarrage du serveur.
- Les filtres de sécurité réduisent les risques sans les supprimer. Le code généré doit toujours être relu.
