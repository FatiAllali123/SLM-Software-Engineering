# Assistant génie logiciel — frontend

Interface React (Vite + TypeScript) pour la plateforme d'assistance au génie logiciel :
analyse de code, génération de tests, revue de code, DevOps et exécution isolée.
Le backend FastAPI correspondant est décrit dans `api_contract.md`.

## Installation

```bash
npm install
```

## Variables d'environnement

Copier `.env.example` vers `.env` puis ajuster si besoin :

```bash
cp .env.example .env
```

| Variable | Rôle | Défaut |
|---|---|---|
| `VITE_API_URL` | Adresse du backend FastAPI | `http://localhost:8000` |
| `VITE_DEMO` | `true` pour utiliser des données d'exemple sans backend | `false` |
| `API_KEY` | Clé d'API, seulement si le backend a la variable `API_KEY`. **Sans préfixe `VITE_`** : le serveur de développement l'ajoute lui-même aux requêtes, elle n'est jamais envoyée au navigateur. | (vide) |

## Lancement

```bash
npm run dev
```

Avec le backend réel démarré sur `http://localhost:8000` (`VITE_DEMO=false`), toutes les
actions appellent l'API. Avec `VITE_DEMO=true`, chaque écran propose des « exemples de
démonstration » (succès, remarques, besoin de validation, erreur) qui ne font aucun
appel réseau — utile pour présenter l'interface sans backend, y compris le flux
d'approbation (réponse 202).

**CORS en développement.** `npm run dev` relaie les appels d'API via le serveur Vite
(voir `vite.config.ts`) : le navigateur n'appelle que sa propre origine
(`http://localhost:5173`), qui transmet ensuite la requête à `VITE_API_URL` côté
serveur. Aucune requête cross-origin n'est donc émise par le navigateur en
développement, quelle que soit la configuration CORS du backend. En production
(`npm run build` + hébergement statique), ce proxy n'existe plus : le navigateur
appelle `VITE_API_URL` directement, et le backend doit alors autoriser l'origine du
site dans sa configuration CORS.

## Vérifications

```bash
npm run build   # vérification des types + build de production
npm run lint     # oxlint
npm run test     # Vitest (affichage des erreurs, du 202, du DevOps tolérant)
```

## Écrans

- **Tableau de bord** (`/`) — raccourcis vers les 5 types de tâche, et activité de la
  session en cours (identifiant de requête, tâche, statut, heure). Rien n'est
  sauvegardé sur disque et le code envoyé n'y est jamais affiché.
- **Nouvelle analyse** (`/nouvelle-analyse`) — colle du code Python, choisit le mode
  (un seul agent / plusieurs agents) et active une ou plusieurs tâches parmi Analyse,
  Génération de tests et Revue. Chaque tâche activée appelle la porte correspondante
  (`/analyze`, `/generate-tests`, `/review`).
- **Résultats** (`/resultats`) — déroulé des tâches lancées, avec pour chacune son
  statut, le détail du résultat, et, si nécessaire, le panneau d'approbation
  (réponse 202 : raisons expliquées en français, boutons Approuver / Refuser).
- **DevOps** (`/devops`) — colle un Dockerfile, un workflow CI ou un journal de build ;
  affiche verdict, liste de contrôle, problèmes détectés et actions prioritaires,
  tolérant les champs absents du mode stub du backend.
- **Exécution** (`/execution`) — exécute un script Python dans le bac à sable isolé et
  affiche sortie standard, erreur standard, code de sortie et dépassement de temps.

Voir `NOTES.md` pour le détail des écarts assumés par rapport aux maquettes et des
limites de l'API prises en compte.
