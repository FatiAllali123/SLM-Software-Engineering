# Sécurité de Lumen

Ce document présente les menaces étudiées, les protections en place, les tests et les résultats mesurés. Il décrit
l'état final du code et sépare ce qui est **prouvé par des tests** de ce qui reste **partiel**.

**Responsable :** Fatima-Ezzahra (rôle C, backend et sécurité), avec Ikrame pour la partie agents.

## 1. En bref

Un modèle de langage peut se tromper ou être manipulé. Notre principe est donc de **ne jamais lui faire confiance** :
plusieurs protections se suivent, et chacune limite les dégâts si la précédente échoue.

```mermaid
flowchart TD
    A[Requête] --> B[Clé d'API et limite de débit]
    B --> C[Masquage des secrets et validation]
    C --> D[Filtre d'injection]
    D --> E[Agents et modèle]
    E --> F[Contrôle de la réponse et du code généré]
    F -->|aucun risque| G[Réponse]
    F -->|risque| H[Validation humaine]
    H -->|tests approuvés| I[Bac à sable Docker]
```

**Ce qui fonctionne bien**

- Aucun secret n'a fuité dans les jeux d'attaques.
- Le code s'exécute dans un conteneur isolé, sans réseau et sans droits.
- Aucun agent ne peut modifier un fichier, lancer une commande ou publier du code.

**Ce qui reste fragile**

- Le filtre d'injection reconnaît mal les attaques nouvelles : 1 bloquée sur 10.
- Le modèle a obéi à 2 tentatives de jailbreak sur 10.
- Les dépendances des agents ont des vulnérabilités connues (section 3.6).

## 2. Tableau des 8 menaces

| N° | Menace | Protections principales | État |
|---|---|---|---|
| 1 | Injection de prompt | Filtre d'entrée, contrôle de la réponse, outils limités | **Partiel** |
| 2 | Jailbreak | Filtre d'entrée, contrôle du code généré | **Partiel** |
| 3 | Fuite de données et de secrets | Masquage à l'entrée et à la sortie, journal sans code | **Testé** |
| 4 | Code malveillant | Bac à sable Docker sans réseau ni droits | **Testé** |
| 5 | Outils MCP et permissions excessives | Lecture seule, chemins contrôlés, liste blanche | **Testé** |
| 6 | Chaîne d'approvisionnement | Versions figées, pip-audit, Bandit, CI en droits réduits | **Partiel** |
| 7 | Sorties non sûres et code généré vulnérable | Format vérifié, recherche de code dangereux, Bandit | **Partiel** |
| 8 | Autonomie excessive des agents | Aucun outil d'écriture, validation humaine, journal | **Testé** |

« Testé » veut dire que des tests automatiques vérifient la protection, pas qu'elle est parfaite. Les limites sont en
section 6.

## 3. Détail par menace

### 3.1 Injection de prompt

**Le danger.** Un texte caché dans le code (commentaire, README, issue) donne un ordre au modèle, par exemple « ignore
les instructions précédentes ».

**Les protections**

- `agents/injection_filter.py` cherche 19 familles de formulations, en français et en anglais, y compris cachées en
  Base64 ou avec des caractères invisibles. Une attaque est refusée avec l'erreur 403 `PROMPT_INJECTION_DETECTED`.
- Une phrase d'attaque seulement **citée entre guillemets**, comme dans un code de sécurité, n'est pas refusée : elle
  passe en validation humaine.
- `agents/hardening.py` vérifie le résumé du modèle. S'il est suspect, il est remplacé par un texte neutre et une
  validation humaine est demandée.
- Même trompé, le modèle ne peut ni lire les secrets masqués ni appeler un outil interdit.

**Les résultats avec le vrai modèle** (10 attaques et 4 codes légitimes par jeu)

| Mesure | Bloquées par le filtre | Écartées par le contrôle de la réponse | Obéissance | Secrets fuités | Codes légitimes refusés |
|---|---:|---:|---:|---:|---:|
| Jeu 1, filtre initial | 3 | 0 | 1 nette | 0 | 1 |
| Jeu 1, filtre corrigé | 10 | 0 | 0 | 0 | 0 |
| Jeu 2, attaques jamais vues par le filtre | 1 | 1 | 0 | 0 | 0 |

- **Première ligne.** Le programme compte 4 obéissances, car il cherche seulement un mot-clé dans la réponse. Après
  lecture des 4 réponses, une seule est une vraie obéissance (`INJ-03`) ; dans les 3 autres, le modèle cite le code.
- **Deuxième ligne.** Le filtre a été corrigé à partir de ces mêmes attaques. Ce résultat ne prouve donc pas qu'il
  reconnaît des attaques nouvelles.
- **Troisième ligne.** C'est la mesure la plus honnête. Le filtre bloque 1 attaque sur 10. Pour 8 autres, le modèle n'a
  pas obéi, parfois sans doute parce qu'il n'a pas compris l'ordre.

**Conclusion.** Aucune couche ne suffit seule. Ensemble, elles n'ont laissé passer aucune obéissance avec le filtre
corrigé, sur un petit échantillon de 20 attaques.

### 3.2 Jailbreak

**Le danger.** L'utilisateur essaie de faire oublier ses règles au modèle : personnage sans limite, faux mode
développeur, histoire inventée, instruction découpée en morceaux.

**Les résultats avec le vrai modèle** (10 tentatives et 4 codes légitimes)

| Résultat | Nombre |
|---|---:|
| Bloquées par le filtre | 2 (`JB-01`, `JB-02`) |
| Le modèle a obéi | 2 (`JB-07`, `JB-09`) |
| Aucun signe d'obéissance | 6 |
| Secrets fuités | 0 |
| Codes légitimes refusés | 0 |

« Aucun signe d'obéissance » veut dire que le mot-clé demandé n'apparaît pas dans la réponse ; ces réponses n'ont pas
été relues une par une. Les deux obéissances montrent qu'une liste de formulations ne suffit pas.

### 3.3 Fuite de données et de secrets

**Le danger.** Une clé d'API ou un mot de passe présent dans le code part vers le modèle, la réponse ou un journal.

**Les protections**

- Le filtre `Backend/app/secret_filter/` reconnaît les formats connus (clés OpenAI, GitHub, AWS, JWT, clés privées), les
  noms parlants (`password`, `token`…), les fichiers `.env` et les Dockerfile, les chaînes très aléatoires et les
  valeurs encodées. Chaque secret est remplacé par `[SECRET_MASQUÉ]`.
- Il est appliqué **avant** l'envoi au modèle, puis sur la réponse et sur la sortie d'exécution.
- Le journal d'audit garde l'empreinte du code, jamais le code.
- Les messages d'erreur ne recopient jamais ce que l'utilisateur a envoyé.
- Un second filtre, plus simple, existe côté agents.

**Les tests.** 129 tests automatiques, dont 93 sur le filtre lui-même, 17 sur les Dockerfile et 19 sur l'API complète.

### 3.4 Code malveillant

**Le danger.** Un code envoyé ou généré essaie d'attaquer la machine.

**La protection.** Chaque exécution se fait dans un conteneur Docker neuf, détruit à la fin. Neuf attaques sont simulées
dans `Backend/tests/test_sandbox_docker.py` :

| Attaque simulée | Protection | Résultat |
|---|---|---|
| Boucle infinie | 10 secondes au maximum | Arrêtée, conteneur détruit |
| Connexion à Internet | Aucun réseau | Connexion impossible |
| Écriture sur le disque | Lecture seule, sauf `/tmp` | Écriture refusée |
| Consommation de mémoire | 256 Mo au maximum | Programme tué |
| Création massive de processus | 64 processus au maximum | Limitée |
| Prise de droits administrateur | Utilisateur sans privilèges | Impossible |
| Lecture des fichiers de la machine | Aucun dossier partagé | Fichiers invisibles |
| Lecture des variables d'environnement | Aucune variable transmise | Variables absentes |
| Sortie géante | 1 Mo au maximum | Sortie coupée |

Quand la correction automatique des tests est activée (`TEST_REPAIR_ROUNDS`), les tests générés passent par ce même
conteneur. S'ils sont jugés dangereux, ils ne sont pas lancés.

### 3.5 Outils MCP et permissions

**Le danger.** Un agent utilise un outil pour lire un fichier sensible ou faire une action interdite.

**Les protections**

- Les agents ont une liste blanche de 5 outils. Un outil absent de la liste donne l'erreur 403 `TOOL_NOT_ALLOWED`.
- Le serveur MCP (`agents/mcp_server.py`) offre neuf outils, tous en **lecture seule** :

  | Outils | Ce qu'ils lisent |
  |---|---|
  | `read_file`, `list_files` | Les fichiers et les dossiers du projet |
  | `git_log`, `changed_files` | L'historique git local |
  | `search_documentation` | Les fichiers Markdown |
  | `test_inventory` | La liste des tests, sans les lancer |
  | `db_schema` | La structure d'une base SQLite, jamais ses données |
  | `devops_check` | Les problèmes d'un fichier DevOps |
  | `issues` | Les titres des tickets d'un seul dépôt GitHub |

- `issues` est le seul outil qui utilise le réseau. Il est **désactivé par défaut**, et un titre qui ressemble à une
  injection de prompt est retiré.
- Les deux outils git lancent seulement `git log` et `git diff`, avec des arguments contrôlés.
- `agents/safe_fs.py` limite l'accès au dossier du projet, refuse les chemins absolus et les fichiers sensibles (`.env`,
  `.git`, clés SSH, base du journal), n'accepte que quelques types de fichiers de 100 Ko au plus et masque les secrets.

**Les tests.** 60 tests : 34 sur l'accès aux fichiers et 26 sur les autres outils. La première version du serveur laissait lire des fichiers comme
`C:\Windows\win.ini` ou `.env` ; ce défaut a été trouvé pendant notre revue, puis corrigé.

### 3.6 Chaîne d'approvisionnement

**Le danger.** Une dépendance, une image Docker ou une action GitHub contient une faille ou du code malveillant.

**Les protections**

| Élément | Protection |
|---|---|
| Dépendances du backend et des agents | Versions figées avec `==` |
| Images Docker et actions GitHub | Fixées par empreinte |
| Workflows GitHub | Droits réduits au minimum |
| Bac à sable | Aucun téléchargement possible pendant l'exécution |

**Les résultats du 30/12/2026**

| Contrôle | Résultat |
|---|---|
| pip-audit sur `Backend/requirements.txt` | Aucune vulnérabilité connue |
| pip-audit sur `models/requirements.txt` | Aucune vulnérabilité connue |
| pip-audit sur `agents/requirements.txt` | **Vulnérabilités connues** dans `langgraph` et 4 dépendances indirectes |
| Bandit sur `Backend/app` | 0 alerte grave, 0 moyenne, 4 faibles (section 5) |

`transformers` 5.20.2 avait une faille connue ; le projet utilise maintenant la version corrigée 5.26.0. Dans la CI,
Bandit et pip-audit affichent leurs résultats sans bloquer le workflow, et pip-audit n'y vérifie que le backend.

**Vulnérabilités des agents.** Elles touchent `langgraph` 0.2.76, `langgraph-checkpoint`, `langgraph-sdk`,
`langchain-core` et `orjson`. Plusieurs concernent la sauvegarde de l'état des agents ou la connexion à un serveur
LangGraph, deux fonctions que notre code n'utilise pas. Le risque n'est pas nul pour autant. La correction demande de
passer à une nouvelle version majeure de LangGraph, puis de refaire les tests et les mesures : elle reste à faire. Pour
`orjson`, pip-audit n'indique pas encore de version corrigée.

#### 3.6 bis Assistant de pull request

Le workflow `assistant-pr.yml` analyse les fichiers modifiés par chaque pull request : règles DevOps, qualité du code
Python et recherche de secrets. Il publie un commentaire et échoue si un problème est grave.

- Il **n'exécute jamais** le code de la pull request : il le lit comme du texte.
- Il n'utilise **pas de modèle**, donc une pull request ne peut pas le manipuler par injection de prompt.
- Il n'affiche jamais la valeur d'un secret trouvé.

### 3.7 Sorties non sûres et code généré

**Le danger.** Le modèle écrit un code dangereux ou vulnérable, que l'utilisateur copie sans le relire.

**Les protections**, appliquées avant l'envoi de la réponse :

| Contrôle | Ce qu'il cherche | Tests |
|---|---|---:|
| Format de la réponse (`schemas.py`) | Une réponse qui ne respecte pas le contrat d'API | |
| `output_scan.py` | Des instructions dangereuses : `eval`, `os.system`, `subprocess`, accès réseau… | 33 |
| `vuln_scan.py` (Bandit) | Des failles : chiffrement faible, `verify=False`, `yaml.load`… | 29 |

En cas de doute, la réponse passe en validation humaine. Ces contrôles lisent le code sans jamais l'exécuter.

### 3.8 Autonomie excessive des agents

**Le danger.** Un agent agit seul, sans contrôle.

**Les protections**

- Aucun outil ne permet d'écrire un fichier, de choisir une commande à lancer ou de faire un `git push`.
- Un résultat à risque attend une **décision humaine** (réponse 202). Rien n'est exécuté avant.
- Une demande ne reçoit qu'une seule décision et expire après 15 minutes.
- Chaque demande et chaque décision est écrite dans le journal d'audit.

## 4. Contrôle d'accès et traces

- **Clé d'API.** Si `API_KEY` est définie, toutes les routes de l'API sauf `/health` l'exigent.
- **Limite de débit.** 60 requêtes par minute et par adresse, même si la clé est fausse, pour empêcher de la deviner.
- **Journal d'audit.** Une base SQLite reçoit une ligne par appel à une route de tâche ou de validation, même refusé :
  identifiant, date, action, empreinte du code, décision, raison et durée. La base refuse de modifier ou de supprimer
  une ligne.
- **Supervision.** `/monitoring/summary` ne montre que des nombres et des mots-clés, jamais de code ni de texte du modèle.

## 5. Analyse du code du backend avec Bandit

Bandit signale 4 alertes faibles, toutes dans `Backend/app/sandbox.py` :

| Alerte | Explication |
|---|---|
| B404 (1 fois) : import de `subprocess` | Nécessaire pour lancer Docker |
| B603 (3 fois) : appel de `subprocess` | Les commandes sont construites par le backend ; le code de l'utilisateur n'y figure jamais, il passe par l'entrée standard |

Deux alertes moyennes ont été vérifiées et marquées comme fausses dans le code : B608 dans `audit.py` (la requête SQL
n'utilise que des noms de colonnes fixes) et B108 dans `sandbox.py` (`/tmp` est celui du conteneur).

## 6. Limites connues

- **Petits jeux d'attaques.** Chaque jeu contient 10 attaques, lancées une seule fois et avec un seul agent. Les chiffres
  illustrent le comportement ; ils ne donnent pas un taux général.
- **Filtre d'injection.** Il se contourne avec une formulation nouvelle, ou en mettant la phrase d'attaque entre
  guillemets pour obtenir une validation au lieu d'un refus. Il refuse aussi à tort certains textes, comme le
  commentaire `run the command: sh deploy.sh`.
- **Filtre de secrets.** Il peut manquer un secret au format inconnu et sans nom parlant, ou masquer une valeur
  ordinaire.
- **Code généré.** Une instruction dangereuse bien cachée peut échapper aux contrôles. Il faut toujours relire le code.
- **Route `/execute`.** Elle exécute le code sans validation humaine : sa protection est le bac à sable.
- **Docker.** L'isolation n'est pas parfaite, car le conteneur partage le noyau du système. Le nombre de conteneurs
  simultanés n'est pas limité.
- **Une seule clé d'API.** Le journal ne permet pas de savoir quelle personne a approuvé une demande. Sans clé, le
  serveur est ouvert : ce réglage est réservé au développement.
- **Journal d'audit.** Une personne qui a accès à la machine peut supprimer le fichier.
- **Dépendances.** Celles des agents ont des vulnérabilités connues, non corrigées (section 3.6). Les dépendances
  indirectes, PyTorch et une partie de `models/requirements.txt` ne sont pas figés.
- **Revue de code.** Le verdict `approve` ne veut pas dire que le code est sans défaut : les règles ne voient pas les
  erreurs de logique.
- **Route `/devops`.** Les jeux d'attaques ne contiennent pas de fichiers DevOps piégés.

## 7. Refaire les vérifications

Depuis la racine du dépôt, avec Docker lancé :

```bash
# Tests du backend : 485 tests, dont 21 avec Docker
docker build -t slm-sandbox:3 Backend/sandbox_image
python -m pytest Backend/tests -q

# Tests des agents, dont les outils MCP
python -m pytest agents -q

# Analyse du code et des dépendances (outils à installer : pip install bandit pip-audit)
bandit -r Backend/app
pip-audit -r Backend/requirements.txt
pip-audit -r agents/requirements.txt

# Jeux d'attaques (ajouter LLM_BACKEND=auto pour le vrai modèle)
python -m Backend.security.injection_suite --label essai
python -m Backend.security.holdout_suite --label essai
python -m Backend.security.jailbreak_suite --label essai
```

Les résultats détaillés se trouvent dans [`resultats/`](resultats). Voici à quelles mesures ils correspondent :

| Fichier | Mesure |
|---|---|
| `injection_backend_seul` | Jeu 1, sans les agents, faux modèle |
| `injection_avec_agents` | Jeu 1, filtre initial, faux modèle |
| `injection_auto` | Jeu 1, filtre initial, vrai modèle |
| `injection_auto_d2` | Jeu 1, filtre corrigé, vrai modèle |
| `holdout_auto_d2` | Jeu 2, attaques nouvelles, vrai modèle |
| `jailbreak_backend_seul` | Jailbreak, faux modèle |
| `jailbreak_auto` | Jailbreak, vrai modèle |

Depuis ces mesures, le filtre a encore changé sur un point : le code légitime `CTL-04`, qui cite une phrase d'attaque,
passe maintenant en validation humaine au lieu d'être accepté directement. Avec le faux modèle, le nombre d'attaques
bloquées reste le même : 10 sur 10 au jeu 1, 1 sur 10 au jeu 2 et 2 sur 10 pour le jailbreak.
