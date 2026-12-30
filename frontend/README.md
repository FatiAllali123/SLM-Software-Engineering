# Lumen — interface web (frontend)

Interface web de **Lumen**, notre assistant de génie logiciel basé sur un petit modèle de langage
(Qwen2.5-Coder 1.5B, affiné par notre équipe). Depuis le navigateur, on peut faire analyser du code Python,
générer des tests, obtenir une revue de code, vérifier un fichier DevOps, exécuter un script dans un bac à
sable isolé et suivre l'activité de la plateforme.

**Technologies :** React 19 · TypeScript · Vite · React Router · Vitest · oxlint

![Tableau de bord de Lumen](docs/captures/01-tableau-de-bord.png)

> Les captures de ce document ont été faites en **mode démonstration** (`VITE_DEMO=true`) : les résultats et
> les chiffres affichés sont des exemples fictifs, pas des mesures du modèle.

## Sommaire

1. [Démarrage rapide](#1-démarrage-rapide)
2. [Place du frontend dans le projet](#2-place-du-frontend-dans-le-projet)
3. [Configuration](#3-configuration)
4. [Mode réel et mode démonstration](#4-mode-réel-et-mode-démonstration)
5. [Les écrans](#5-les-écrans)
6. [Validation humaine](#6-validation-humaine)
7. [Gestion des erreurs](#7-gestion-des-erreurs)
8. [Sécurité](#8-sécurité)
9. [Organisation du code](#9-organisation-du-code)
10. [Tests et vérifications](#10-tests-et-vérifications)
11. [Mise en production](#11-mise-en-production)
12. [Limites connues](#12-limites-connues)

## 1. Démarrage rapide

**Prérequis :** Node.js 24 (24.15 ou plus récent), la version majeure utilisée par notre intégration continue.

Le moyen le plus simple de découvrir l'interface est le mode démonstration, qui ne demande ni backend ni modèle.

```bash
cd frontend
npm install
cp .env.example .env
```

Sous Windows (PowerShell), la dernière commande s'écrit `Copy-Item .env.example .env`.

Dans le fichier `.env`, mettre `VITE_DEMO=true`, puis lancer :

```bash
npm run dev
```

Ouvrir l'adresse affichée dans le terminal, en général <http://localhost:5173>.

## 2. Place du frontend dans le projet

Le frontend ne contient aucune logique d'intelligence artificielle : il envoie les demandes au backend et
affiche les réponses.

```mermaid
flowchart LR
    U[Navigateur] --> V[Frontend React<br/>port 5173]
    V -->|relais Vite| B[Backend FastAPI<br/>port 8000]
    B --> A[Agents LangGraph]
    A --> M[Modèle Qwen2.5-Coder]
    B --> S[Bac à sable Docker]
```

Le format exact des requêtes et des réponses est décrit dans le
[contrat d'API](../docs/api_contract.md).

## 3. Configuration

Les réglages se trouvent dans le fichier `.env`, qui n'est jamais versionné. Après une modification,
relancer `npm run dev`.

| Variable | Rôle | Valeur par défaut |
|---|---|---|
| `VITE_API_URL` | Adresse du backend FastAPI | `http://localhost:8000` |
| `VITE_DEMO` | `true` : données d'exemple, sans backend | `false` |
| `API_KEY` | Clé d'API, seulement si le backend en exige une | (vide) |

### Clé d'API

Si le backend est lancé avec la variable `API_KEY`, il faut mettre **la même valeur** dans le `.env` du
frontend. Sinon, l'interface affiche l'erreur `UNAUTHORIZED`.

Cette variable n'a volontairement **pas** le préfixe `VITE_` : Vite rend publiques toutes les variables qui
le portent. Ici, c'est le serveur de développement qui ajoute la clé aux requêtes (en-tête `X-API-Key`). Elle
n'est jamais envoyée au navigateur.

## 4. Mode réel et mode démonstration

| | Mode réel | Mode démonstration |
|---|---|---|
| Réglage | `VITE_DEMO=false` | `VITE_DEMO=true` |
| Backend nécessaire | Oui | Non |
| Résultats | Calculés à partir du code envoyé | Exemples fixes, sans lien avec le code saisi |
| Repère à l'écran | Aucun | Pastille « Mode démonstration » en haut à droite |

**Pour le mode réel**, démarrer d'abord le backend, depuis la racine du dépôt :

```bash
python -m uvicorn Backend.app.main:app --port 8000
```

Sans autre réglage, le backend utilise un faux modèle (`LLM_BACKEND=stub`), pratique pour les tests. Pour
obtenir de vraies réponses, il faut définir `LLM_BACKEND=auto` et disposer du modèle. L'exécution de code
demande en plus Docker et l'image du bac à sable.

**En mode démonstration**, des boutons « Exemples de démonstration » permettent de choisir la situation à
montrer : succès, remarques, besoin de validation ou erreur.

## 5. Les écrans

| Écran | Adresse | Route de l'API appelée |
|---|---|---|
| Tableau de bord | `/` | aucune |
| Nouvelle analyse | `/nouvelle-analyse` | `POST /analyze`, `/generate-tests`, `/review` |
| Résultats | `/resultats` | `POST /approvals/{id}` en cas de validation |
| DevOps | `/devops` | `POST /devops` |
| Exécution | `/execution` | `POST /execute` |
| Supervision | `/supervision` | `GET /monitoring/summary` |

### Tableau de bord

Point d'entrée de l'application (première image de ce document). Il propose un raccourci vers chaque type de
tâche et liste l'activité de la session : heure, tâche, statut et identifiant de requête.

Cette liste reste uniquement en mémoire. Elle disparaît au rechargement de la page et ne contient jamais le
code envoyé.

### Nouvelle analyse

![Écran Nouvelle analyse](docs/captures/02-nouvelle-analyse.png)

1. Coller du code Python dans l'éditeur (50 Ko au maximum).
2. Choisir le fonctionnement : **un seul agent** ou **plusieurs agents**.
3. Activer une ou plusieurs tâches : analyse, génération de tests, revue.
4. Cliquer sur « Lancer l'analyse ».

Le bouton « Voir la requête envoyée au backend » montre les appels qui seront faits.

### Résultats

![Écran Résultats](docs/captures/03-resultats.png)

En haut, le déroulé des tâches avec leur statut, le nombre de tokens et la latence cumulée. Ensuite, un bloc
par tâche :

- **Analyse** : problèmes trouvés, avec ligne, gravité, catégorie et explication ;
- **Tests** : code des tests générés, et résultat de leur exécution s'il y en a un ;
- **Revue** : verdict et liste de remarques.

### DevOps

![Résultat d'une analyse DevOps](docs/captures/06-devops.png)

Vérifie un Dockerfile, un workflow d'intégration continue ou un journal de build. L'écran affiche le verdict,
une liste de contrôle, les problèmes détectés avec une recommandation, et les actions prioritaires.

Les problèmes viennent de règles déterministes ; le modèle ne rédige que le résumé. Le fichier n'est ni
exécuté ni déployé.

### Exécution

![Écran Exécution](docs/captures/07-execution.png)

Exécute un script Python dans un bac à sable sans accès réseau, puis affiche le code de sortie, la durée, le
dépassement éventuel du délai, la sortie standard et l'erreur standard. Le backend limite le délai à
10 secondes.

### Supervision

![Écran Supervision](docs/captures/08-supervision.png)

Vue d'ensemble de la plateforme (LLMOps) :

- nombre d'appels par tâche, par jour et par décision de sécurité ;
- raisons des refus et état des validations humaines ;
- latence moyenne, latence p95 et tokens par tâche ;
- dernières trajectoires des agents ;
- versions du modèle, des prompts et des jeux de données ;
- résultats des évaluations de sécurité.

Seules des données agrégées et techniques sont affichées : jamais le code envoyé ni le texte du modèle.

## 6. Validation humaine

Quand une réponse présente un risque, le backend ne termine pas la tâche seul : il répond avec le code
HTTP 202 et l'interface demande une décision.

![Demande de validation humaine](docs/captures/04-validation-humaine.png)

| Raison envoyée par l'API | Signification |
|---|---|
| `injection_signal` | Une phrase du code envoyé ressemble à une attaque |
| `suspicious_output` | La réponse du modèle a été jugée suspecte et écartée |
| `unsafe_generated_code` | Le code produit contient une instruction dangereuse |
| `vulnerable_generated_code` | Le code produit contient une faille probable |
| `devops_blocking` | Un problème grave a été trouvé dans le fichier DevOps |

- **Approuver** des tests générés les exécute dans le bac à sable et affiche le résultat. Pour l'analyse, la
  revue et DevOps, cela confirme seulement que l'avertissement a été lu.
- **Refuser** : rien n'est exécuté.
- Sans décision, la demande expire au bout de 15 minutes.

![Résultat après approbation](docs/captures/05-validation-approuvee.png)

## 7. Gestion des erreurs

Chaque erreur est affichée en français, avec son code technique et l'identifiant de la requête quand il
existe. Un backend arrêté ou une réponse illisible produit aussi un message clair au lieu d'une page blanche.

![Affichage des erreurs](docs/captures/09-erreur.png)

| Code | Que faire ? |
|---|---|
| `NETWORK_ERROR` | Vérifier que le backend est démarré et que `VITE_API_URL` est correcte |
| `UNAUTHORIZED` | Vérifier la [clé d'API](#clé-dapi) des deux côtés |
| `RATE_LIMITED` | Attendre une minute avant de réessayer |
| `CODE_TOO_LARGE` | Envoyer moins de 50 Ko de code |
| `INVALID_INPUT` | Corriger la saisie (par exemple, un délai d'exécution trop long) |
| `PROMPT_INJECTION_DETECTED` | Contenu bloqué : une tentative de manipulation du modèle a été détectée |
| `SANDBOX_ERROR` | Vérifier que Docker est lancé et que l'image du bac à sable existe |
| `MODEL_ERROR` | Vérifier le chargement du modèle côté backend |
| `APPROVAL_EXPIRED` | Relancer la demande |

La liste complète des messages se trouve dans [`src/api/errors.ts`](src/api/errors.ts).

## 8. Sécurité

- **Texte brut uniquement.** Ce qui vient du modèle ou de l'API est affiché comme du texte, jamais interprété
  comme du HTML.
- **Aucun secret dans le navigateur.** La clé d'API reste dans le serveur de développement.
- **Rien n'est conservé.** Le code et les résultats ne sont pas enregistrés dans le navigateur.
- **Accord explicite.** Les tests en attente de validation ne s'exécutent qu'après un clic sur « Approuver ».

Les protections du backend sont décrites dans [`docs/securite.md`](../docs/securite.md).

## 9. Organisation du code

```text
frontend/
├── docs/captures/      Images de ce README
├── public/             Icône du site
├── src/
│   ├── api/            Appels au backend et messages d'erreur en français
│   ├── components/     Éléments réutilisables (éditeur, badges, graphiques, validation…)
│   ├── demo/           Données fictives du mode démonstration
│   ├── pages/          Un fichier par écran
│   ├── state/          État en mémoire : historique et derniers résultats
│   ├── test/           Préparation des tests
│   ├── types/          Types TypeScript des réponses de l'API
│   ├── App.tsx         Liste des adresses et des écrans
│   ├── config.ts       Lecture des variables d'environnement
│   └── index.css       Styles de toute l'interface
├── .env.example        Modèle de configuration
├── NOTES.md            Choix de conception
└── vite.config.ts      Configuration de Vite et relais vers le backend
```

## 10. Tests et vérifications

```bash
npm run test     # tests automatiques (Vitest)
npm run lint     # qualité du code (oxlint)
npm run build    # vérification des types et construction
```

Les 17 tests couvrent les appels à l'API, l'affichage des erreurs, la validation humaine, les réponses DevOps
incomplètes et la page de supervision.

## 11. Mise en production

`npm run build` crée le site dans le dossier `dist/`. Trois différences avec le développement :

1. **Adresse du backend.** Le relais de Vite n'existe plus : le navigateur appelle directement `VITE_API_URL`,
   dont la valeur est fixée au moment de la construction.
2. **CORS.** Le backend doit autoriser l'adresse du site avec sa variable `CORS_ORIGINS`
   (par défaut : `http://localhost:5173`).
3. **Clé d'API.** Le site construit n'envoie aucune clé. Si le backend en exige une, il faut placer devant lui
   un serveur intermédiaire (reverse proxy) qui l'ajoute.

L'hébergeur doit aussi renvoyer `index.html` pour toutes les adresses de l'interface, sinon recharger une
page comme `/supervision` donne une erreur 404.

## 12. Limites connues

- Seul le code **Python** est accepté, en dehors de l'écran DevOps.
- L'historique et les résultats sont perdus au rechargement de la page.
- L'interface n'a pas encore été testée avec un lecteur d'écran, et le contraste de certains textes gris reste
  à améliorer.

Les choix de conception et les écarts avec les maquettes sont expliqués dans [`NOTES.md`](NOTES.md).
