# Lumen — assistant de génie logiciel basé sur un petit modèle de langage

**Efficient Small Language Models for Intelligent Software Engineering, Testing and DevOps**

Projet réalisé par des étudiantes de la filière LSI3, Faculté des Sciences et Techniques de Tanger, 2026-2027.

| Membre | Partie réalisée |
|---|---|
| **Fatima-Ezzahra Allali** | Backend, sécurité, interface web, CI/CD et supervision |
| **Mina Bouzid** | Comparaison des modèles, fine-tuning, optimisation des tokens et maquettes |
| **Ikrame Houzane** | Agents LangGraph, outils MCP, agent DevOps et évaluation des agents |
| **Salma Azhich** | Intégration du modèle, optimisation de l'inférence et mesures GPU / CPU |

![Tableau de bord de Lumen](frontend/docs/captures/01-tableau-de-bord.png)

## Sommaire

1. [Présentation de Lumen](#1-présentation-de-lumen)
2. [Principaux résultats](#2-principaux-résultats)
3. [Architecture](#3-architecture)
4. [L'application en images](#4-lapplication-en-images)
5. [Choix du modèle](#5-choix-du-modèle)
6. [Fine-tuning](#6-fine-tuning)
7. [Optimisation des performances](#7-optimisation-des-performances)
8. [Les agents](#8-les-agents)
9. [Backend](#9-backend)
10. [Sécurité](#10-sécurité)
11. [DevOps, CI/CD et supervision](#11-devops-cicd-et-supervision)
12. [Études d'ablation](#12-études-dablation)
13. [Couverture de l'énoncé](#13-couverture-de-lénoncé)
14. [Installation](#14-installation)
15. [Organisation du dépôt](#15-organisation-du-dépôt)
16. [Limites et perspectives](#16-limites-et-perspectives)
17. [Conclusion](#17-conclusion)

## 1. Présentation de Lumen

Lumen aide un développeur à contrôler son code Python et ses fichiers DevOps. Depuis une page web, il peut :

- **analyser** un code : bugs, failles, qualité ;
- **générer des tests** unitaires, les exécuter et les faire corriger ;
- obtenir une **revue de code** ;
- vérifier un **Dockerfile**, un **workflow CI** ou un **journal de build** ;
- **exécuter** un script dans un environnement isolé ;
- **suivre** l'activité et les performances de la plateforme.

**La question du projet.** Les grands modèles de langage demandent beaucoup de mémoire et de calcul. Un petit modèle,
spécialisé et bien encadré, peut-il rendre des services utiles en génie logiciel avec peu de ressources ?

**Notre idée principale : les règles décident, le modèle rédige.** Les problèmes signalés et les verdicts viennent
de règles vérifiables. Le petit modèle écrit les résumés, les tests et les explications. Lumen reste ainsi prévisible,
même avec un modèle de 1,5 milliard de paramètres.

## 2. Principaux résultats

| Sujet | Résultat |
|---|---|
| **Peu de ressources** | Le modèle choisi utilise 3,12 Go de mémoire GPU, le plus faible des 4 modèles comparés |
| **Quantification 4 bits** | Mémoire divisée par 2,6 (1,20 Go), sans perte de correction mesurable |
| **Génération de code** | 114 problèmes HumanEval réussis sur 164 avec le modèle utilisé dans Lumen |
| **Fine-tuning léger** | 41 minutes et 1,77 Go de mémoire GPU ; réponses 35 % plus courtes sur nos 15 prompts |
| **Tests générés** | De 7 à 11 fichiers de tests valides sur 20 grâce à la correction automatique |
| **Agent DevOps** | 56 cas de validation sur 56 conformes aux règles attendues |
| **Sécurité** | Aucun secret divulgué dans nos 30 attaques avec le vrai modèle |
| **Qualité du projet** | 907 tests Python et 17 tests d'interface ; indice de maintenabilité moyen de 65,1 sur 100 |

## 3. Architecture

```mermaid
flowchart LR
    U[Développeur] --> F[Interface React]
    F --> B[Backend FastAPI]
    B --> A[Agents LangGraph]
    A --> M[Qwen2.5-Coder 1.5B<br/>+ adaptateur LoRA]
    B --> S[Bac à sable Docker]
    B --> J[(Journal d'audit<br/>et mesures)]
    T[Serveur MCP<br/>lecture seule] -.-> A
    G[GitHub Actions] -.-> A
```

| Couche | Technologies | Rôle |
|---|---|---|
| Interface | React, TypeScript, Vite | Envoyer les demandes et afficher les résultats |
| Backend | FastAPI, SQLite | Contrôler, sécuriser et enregistrer chaque demande |
| Agents | LangGraph, MCP | Organiser le travail et appliquer les règles |
| Modèle | Transformers, PEFT, bitsandbytes | Rédiger les réponses |
| Exécution | Docker | Lancer le code sans risque pour la machine |

**Le parcours d'une demande**

```mermaid
flowchart LR
    A[Code envoyé] --> B[Masquage<br/>des secrets]
    B --> C[Filtre<br/>d'injection]
    C --> D[Règles<br/>et modèle]
    D --> E[Contrôle<br/>du résultat]
    E -->|aucun risque| F[Résultat affiché]
    E -->|risque| G[Validation<br/>humaine]
```

## 4. L'application en images

> Les captures sont faites en **mode démonstration** : les résultats et les chiffres affichés sont des exemples.

**Lancer une analyse.** On colle le code, on choisit un ou plusieurs agents, puis les tâches à effectuer.

![Écran Nouvelle analyse](frontend/docs/captures/02-nouvelle-analyse.png)

**Lire les résultats.** Chaque problème est affiché avec sa ligne, sa gravité et son explication.

![Écran Résultats](frontend/docs/captures/03-resultats.png)

**Garder le contrôle.** Si un résultat présente un risque, Lumen demande l'accord de l'utilisateur.

![Demande de validation humaine](frontend/docs/captures/04-validation-humaine.png)

**Vérifier un fichier DevOps.** Lumen donne un verdict, une liste de contrôle et les actions prioritaires.

![Écran DevOps](frontend/docs/captures/06-devops.png)

**Superviser la plateforme.** Un écran regroupe les appels, les refus, la latence, les tokens et les versions.

![Écran Supervision](frontend/docs/captures/08-supervision.png)

L'interface possède aussi un écran d'exécution de code. Tous les écrans sont décrits dans le
[README du frontend](frontend/README.md).

## 5. Choix du modèle

**Comment nous avons fait.** Nous avons comparé quatre petits modèles dans les mêmes conditions : même GPU gratuit
(Tesla T4), mêmes 15 prompts de génie logiciel, mêmes 20 problèmes HumanEval et mêmes 9 prompts de sécurité.

![Mémoire, vitesse et énergie des quatre modèles](docs/images/comparaison-modeles.png)

| Modèle | HumanEval réussi | pass@1 / @5 / @10 | Premier token (s) | Latence (s) | F1 vulnérabilités |
|---|---:|---:|---:|---:|---:|
| **Qwen2.5-Coder 1.5B** | 80 % | 85 / 99,5 / 100 % | **0,14** | 8,85 | **0,86** |
| Phi-4-mini | **85 %** | **91 / 99,6 / 100 %** | 0,20 | **6,96** | **0,86** |
| SmolLM3 3B | **85 %** | 86 / 96,4 / 100 % | 0,32 | 8,64 | 0,80 |
| Gemma 3 4B | 80 % | 80 / 80 / 80 % | 0,27 | 29,35 | 0,80 |

*« HumanEval réussi » : une seule réponse par problème. « pass@k » : au moins une bonne réponse parmi k essais.*

**Notre choix : Qwen2.5-Coder 1.5B.** Il est le plus économe en mémoire et le plus rapide. Les autres modèles font un peu
mieux sur certaines mesures de qualité, mais sur 20 problèmes, l'écart entre 80 % et 85 % est d'un seul problème.

Tous les résultats : [README du benchmark](benchmarking/README.md).

## 6. Fine-tuning

**Comment nous avons fait.** Nous avons spécialisé Qwen avec **QLoRA** et **Unsloth**. Cette méthode n'entraîne que
1,18 % des paramètres, ce qui permet de travailler sur un GPU gratuit.

| Élément | Valeur (Run 1) |
|---|---|
| Données | 6 000 exemples Python de Magicoder-OSS-Instruct |
| Précaution | 3 562 exemples proches de nos tests d'évaluation retirés avant la sélection |
| Durée | 41 minutes |
| Mémoire GPU maximale | 1,77 Go |

Trois entraînements ont été réalisés. Pour les Runs 2A et 3, les critères d'acceptation ont été écrits **avant** de voir
les résultats.

![Résultats HumanEval des trois entraînements](docs/images/fine-tuning.png)

| Mesure | Modèle de base | Run 1 |
|---|---:|---:|
| HumanEval complet | 116 / 164 | 114 / 164 |
| pass@1 / pass@5 / pass@10 (20 problèmes) | 85 / 99,5 / 100 % | 85 / 99,5 / 100 % |
| Tokens produits, 15 prompts de génie logiciel | 229,6 | **149,6** |
| Latence moyenne sur ces prompts | 8,51 s | **5,91 s** |
| Énergie brute par tâche | 0,179 Wh | **0,111 Wh** |

**Ce que nous retenons**

- Le fine-tuning ne change pas la correction de façon mesurable : l'écart de 2 problèmes n'est pas significatif.
- Il rend les réponses plus courtes sur nos 15 prompts, donc plus rapides et moins coûteuses. Cet effet dépend de la tâche :
  sur HumanEval, les réponses sont 12 % plus longues.
- Les Runs 2A et 3 n'ont pas atteint leurs critères. **Le Run 1 est utilisé dans Lumen.**

Protocole complet : [README du fine-tuning](finetuning/Readme.md).

## 7. Optimisation des performances

### Quantification

La quantification réduit la précision des poids du modèle pour économiser de la mémoire.

![Effet de la quantification](docs/images/quantification.png)

**NF4 (4 bits)** est le meilleur compromis quand la mémoire est limitée. INT8 est environ 4 fois plus lent que fp16. La
correction ne change pas de façon mesurable d'une précision à l'autre.

### Adaptation à la machine

Lumen choisit seul la configuration selon la carte graphique disponible. Mesures sur les 15 prompts :

| Configuration | Quand | Latence moyenne | Tokens par seconde |
|---|---|---:|---:|
| BF16, GPU | Au moins 6 Go libres | 8,2 s | 17,8 |
| NF4, GPU | De 4 à 6 Go libres | 20,3 s | 9,8 |
| FP32, processeur | Moins de 4 Go libres, ou pas de GPU | 44,3 s | 3,4 |

Les 45 générations de cette campagne ont réussi. Elle a eu lieu dans une autre session que les mesures précédentes : les
chiffres ne se comparent pas directement.

### Autres optimisations

- **KV cache** et **attention SDPA** : actifs et vérifiés pendant la génération.
- **Chargement unique** : le modèle est chargé une fois, puis gardé en mémoire.
- **Batching** : étudié, mais pas activé, car Lumen traite une demande à la fois.
- **Prompts courts** et **contexte réduit** : testés, voir la [section 12](#12-études-dablation).

Détails : [README de la partie LLM](llm/README_LLM_Development_and_Evaluation.md).

## 8. Les agents

Chaque agent a une mission précise. **LangGraph** les organise : une demande peut être traitée par un seul agent, ou par
plusieurs qui se suivent.

| Agent | Ce que font les règles | Ce que fait le modèle |
|---|---|---|
| **Analyse** | Complexité, fonctions trop longues, appels dangereux | Résume le code |
| **Génération de tests** | Prépare la structure des tests | Complète les tests |
| **Débogage** | Récupère l'erreur réelle de pytest | Corrige les tests |
| **Documentation** | Trouve les fonctions sans documentation | Écrit la documentation |
| **Revue** | Calcule les remarques et le verdict | Rédige le commentaire |
| **DevOps** | Applique 33 règles et prépare les corrections | Rédige la synthèse |

L'agent de documentation s'utilise en Python ; les autres sont accessibles depuis l'interface.

### Des tests qui se corrigent

Les tests générés peuvent être lancés dans le bac à sable. S'ils échouent, l'agent de débogage les corrige à partir de
l'erreur réelle. Mesure sur 20 fonctions jamais utilisées pour régler les agents :

![Effet de la correction automatique des tests](docs/images/correction-tests.png)

- La correction augmente le nombre de tests valides et le nombre de bugs détectés. Sur 20 fonctions, c'est une tendance,
  pas encore une preuve statistique.
- Les tests valides couvrent en moyenne **95,6 %** des lignes avec un agent.

### Des outils contrôlés avec MCP

Le **Model Context Protocol** donne aux agents un accès limité au projet. Le serveur propose **9 outils, tous en lecture
seule** : fichiers, historique git, documentation, liste des tests, structure d'une base SQLite, contrôle DevOps et tickets
GitHub (désactivés par défaut).

Détails et mesures : [README des agents](agents/README.md).

## 9. Backend

Le backend relie toutes les parties. Pour chaque demande, il vérifie les entrées, masque les secrets, appelle les agents,
contrôle la réponse et garde une trace.

![Routes de l'API](Backend/docs/captures/01-documentation-swagger.png)

Le code est exécuté dans un **conteneur Docker neuf**, sans réseau, sans droits et limité à 10 secondes et 256 Mo. Il est
détruit à la fin.

Détails : [README du backend](Backend/README.md) et [contrat d'API](docs/api_contract.md).

## 10. Sécurité

Nous avons étudié les 8 menaces de l'énoncé. Notre principe : **ne jamais faire confiance au modèle**, et placer plusieurs
protections à la suite.

| Menace | Protection principale |
|---|---|
| Injection de prompt | Filtre d'entrée et contrôle de la réponse |
| Jailbreak | Filtre d'entrée, contrôle du code généré |
| Fuite de données et de secrets | Masquage à l'entrée et à la sortie |
| Code malveillant | Bac à sable Docker isolé |
| Outils et permissions excessives | Liste blanche, outils en lecture seule |
| Chaîne d'approvisionnement | Versions figées, analyses Bandit et pip-audit |
| Sorties non sûres | Détection de code dangereux et analyse Bandit |
| Autonomie excessive | Validation humaine et journal d'audit |

**Exemple :** une attaque cachée dans un commentaire est refusée.

![Tentative d'injection bloquée](Backend/docs/captures/02-injection-bloquee.png)

**Résultats avec le vrai modèle**

| Jeu de 10 attaques | Bloquées par le filtre | Le modèle a obéi | Secrets divulgués |
|---|---:|---:|---:|
| Injections connues | 10 | 0 | 0 |
| Injections nouvelles | 1 | 0 | 0 |
| Jailbreak | 2 | 2 | 0 |

Le filtre reconnaît bien les attaques connues, moins bien les nouvelles. C'est pour cela que les autres couches existent.
Les 9 attaques simulées contre le bac à sable (boucle infinie, accès au réseau, lecture de fichiers…) sont toutes
contenues.

Analyse complète : [document de sécurité](docs/securite.md).

## 11. DevOps, CI/CD et supervision

**Agent DevOps.** Il contrôle les Dockerfile, les workflows GitHub Actions, les `requirements.txt` et les journaux de CI. Il
propose des corrections et un plan de déploiement, mais ne déploie jamais seul.

**GitHub Actions**

| Workflow | Rôle |
|---|---|
| `ci.yml` | Tests du backend avec Docker, des agents et du frontend ; analyses de sécurité ; construction de l'image |
| `agents-ci.yml` | Qualité et tests des agents, contrôle DevOps |
| `assistant-pr.yml` | Revue automatique de chaque pull request, publiée en commentaire |

**Supervision (LLMOps).** Lumen suit les appels, les refus, la latence, les tokens, les étapes des agents, les versions du
modèle, des prompts et des jeux de données, et les résultats de sécurité. Le code des utilisateurs n'y apparaît jamais.

## 12. Études d'ablation

Une étude d'ablation compare deux versions d'un système pour savoir ce qui apporte vraiment quelque chose. Nous avons fait
les cinq demandées.

| Comparaison | Résultat | Décision |
|---|---|---|
| Modèle de base ou fine-tuné | Correction équivalente, réponses 35 % plus courtes sur nos 15 prompts | Modèle fine-tuné (Run 1) |
| FP16 ou INT8 / NF4 | NF4 : mémoire divisée par 2,6, débit réduit de 27 % | NF4 si la mémoire est limitée |
| Prompt standard ou optimisé | Prompt court : jusqu'à 62 % de tokens en moins, mais 8 à 10 problèmes HumanEval perdus | Prompt standard |
| Contexte complet ou réduit | 27 à 41 % de tokens d'entrée en moins pour trois agents, mais l'analyse passe de 0,90 à 0,33 | Contexte complet |
| Un ou plusieurs agents | Pas de gain démontré ; latence environ 1,6 fois plus élevée | Un agent par défaut |

**L'enseignement :** la solution la plus simple est souvent la meilleure avec un petit modèle. Aller vers plus d'agents ou
moins de contexte n'apporte pas de gain démontré.

## 13. Couverture de l'énoncé

| Demande | Réalisation | Où |
|---|---|---|
| Comparaison de SLM | 4 modèles | [Benchmark](benchmarking/README.md) |
| Fine-tuning efficace | QLoRA avec Unsloth, 3 entraînements | [Fine-tuning](finetuning/Readme.md) |
| Optimisation | Quantification, KV cache, SDPA, prompts, contexte ; batching étudié | [LLM](llm/README_LLM_Development_and_Evaluation.md) |
| Qualité logicielle | Analyse statique, complexité, maintenabilité, dette technique | [Agents](agents/README.md) |
| Tests automatisés | Tests unitaires exécutés et corrigés, couverture ; tests d'intégration, de régression et d'API en ligne de commande | [Agents](agents/README.md) |
| Agents LangGraph | Les 6 agents demandés | [Agents](agents/README.md) |
| MCP | 9 outils en lecture seule sur le dépôt local | [Agents](agents/README.md) |
| DevOps et CI/CD | Agent DevOps, 3 workflows, revue des pull requests | [Backend](Backend/README.md) |
| LLMOps | Écran de supervision, mesures et versions | [Frontend](frontend/README.md) |
| Application web | React, TypeScript et FastAPI | [Frontend](frontend/README.md) |
| Sécurité | 8 menaces étudiées, protections testées | [Sécurité](docs/securite.md) |

**Autres mesures demandées**

| Mesure | Résultat |
|---|---|
| Exécution du code généré | Tout le code extrait compile et s'exécute, pour les 4 modèles |
| Tests générés réussis (Qwen, 2 prompts) | 85,7 % (6 sur 7) |
| Qualité du code généré (Qwen) | Maintenabilité 87,3 sur 100, Pylint 7,64 sur 10 |
| Hallucinations (Qwen) | 0 sur 14 réponses contenant du code |
| Coût estimé par tâche (Qwen) | 0,00086 $ |
| Détection de bugs, 3 prompts (Qwen) | F1 de 0,80 |
| Détection de bugs de logique, 40 codes (Run 1) | F1 de 0 : le modèle juge tous les codes corrects |
| Détection de vulnérabilités, 21 codes vulnérables | 11 trouvées par le modèle de base, 7 par le Run 1 (écart non significatif) |

Ces deux dernières mesures expliquent notre choix de conception : dans Lumen, les décisions reposent sur des règles, pas sur
le jugement du modèle.

## 14. Installation

**Prérequis :** Python 3.10 ou 3.11, Node.js 24 et Docker (pour exécuter du code).

### Voir l'interface seule

Ce mode ne demande ni backend ni modèle.

```bash
git clone https://github.com/FatiAllali123/SLM-Software-Engineering.git
cd SLM-Software-Engineering/frontend
npm install
cp .env.example .env
```

Dans `.env`, mettre `VITE_DEMO=true`, puis lancer `npm run dev` et ouvrir <http://localhost:5173>.

### Lancer l'application complète

**1. Backend**, depuis la racine du dépôt :

```bash
python -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\Activate.ps1
pip install -r Backend/requirements.txt -r agents/requirements.txt
docker build -t slm-sandbox:3 Backend/sandbox_image
```

**2. Vrai modèle.** Installer [PyTorch](https://pytorch.org/get-started/locally/), puis :

```bash
pip install -r models/requirements.txt
export LLM_BACKEND=auto          # Windows : $env:LLM_BACKEND = "auto"
```

Sans cette étape, Lumen fonctionne avec un faux modèle, utile pour les essais.

**3. Démarrer le serveur :**

```bash
python -m uvicorn Backend.app.main:app --port 8000
```

**4. Interface**, dans un second terminal, avec `VITE_DEMO=false` dans `frontend/.env` :

```bash
cd frontend
npm install
npm run dev
```

### Lancer les tests

```bash
python -m pytest Backend/tests agents tests -q
cd frontend && npm run test
```

## 15. Organisation du dépôt

```text
├── Backend/         Serveur, sécurité, bac à sable et tests
├── frontend/        Interface web
├── agents/          Agents LangGraph, serveur MCP et évaluations
├── llm/, models/    Chargement et choix du modèle
├── finetuning/      Données, entraînements, adaptateur et résultats
├── benchmarking/    Comparaison des modèles et quantification
├── docs/            Contrat d'API, sécurité, images et résultats
├── app/             Suivi des expériences des agents et maquettes
├── tests/           Tests du service de modèles
└── .github/         Workflows GitHub Actions
```

## 16. Limites et perspectives

- **Taille des évaluations.** Plusieurs mesures portent sur 10 à 20 cas. Elles montrent des tendances, à confirmer sur des
  jeux plus grands.
- **Capacités du modèle.** Un modèle de cette taille aide à rédiger, mais ne remplace pas une relecture humaine, surtout pour
  les erreurs de logique et les failles.
- **Attaques nouvelles.** Le filtre d'injection peut être renforcé, par exemple avec un classifieur spécialisé.
- **Suite possible :** tester un modèle plus grand, prendre en charge d'autres langages et ajouter des comptes utilisateurs.

Les limites détaillées de chaque partie sont dans son propre README.

## 17. Conclusion

Un petit modèle de langage **peut rendre des services utiles** en génie logiciel avec peu de ressources, à condition d'être
bien encadré. Lumen fonctionne avec 1,2 à 3,1 Go de mémoire GPU selon la précision, ou même sans carte graphique.

Ce qui fait la valeur du système n'est pas seulement le modèle, mais l'ensemble : des règles vérifiables pour décider, un
modèle pour rédiger, un bac à sable pour exécuter et un humain pour valider les opérations sensibles.
