# État d'avancement : Piste 4 (Agents)

**Auteur :** Ikrame Houzane
**Date :** 12 décembre 2026 (mises à jour : 21 décembre, mesure finale sur « test » ; 30 décembre, `main` fusionné dans la branche, ajouts des sections 5.10 à 5.14)
**Branche :** `feature/agents-langgraph`
**Statut :** agents, expériences Q3, Q4, jeu v2 (« dev » et « test »), ablation du contexte et mesure finale sur « test » terminés ; outils MCP étendus, tests de régression/intégration/API, maintenabilité et détection de bugs (précision, rappel, F1) ajoutés le 29 décembre ; `main` a été fusionné dans la branche le 30 décembre sans conflit, la fusion de la branche dans `main` reste à faire ; limites connues en section 7.

## 1. Résumé

| Question | Réponse mesurée | Niveau de preuve |
|---|---|---|
| Un ou plusieurs agents pour générer des tests ? | Pas de gain de qualité démontré, sur « dev » comme sur « test ». Multi-agent : 1,4 à 1,6 fois la latence de génération et 1,8 à 2,3 fois les tokens d'entrée. Sur « test », le multi est meilleur avec le prompt standard (0,30 contre 0,22) et moins bon avec guided2 (0,10 contre 0,15) : pas de direction constante. | 20 fonctions « test » : p = 0,45 (standard) et p = 0,5 (guided2) ; un seul modèle, une exécution par configuration |
| Une boucle de correction améliore-t-elle les tests ? | Oui, modestement. Sur « test » (standard) : single 7 → 11 tests qui passent sur le code correct et score de détection 0,22 → 0,38 (4 fonctions améliorées, aucune dégradée) ; multi 9 → 10 et 0,30 → 0,35. Coût : environ 14 s de plus par fonction pour single. Elle supprime souvent l'assertion fautive au lieu de corriger la valeur. | v1 : 10 fonctions ; « test » : 20 fonctions, p = 0,125 (single) et p = 1,0 (multi), non démontré |
| Un prompt « optimisé » aide-t-il ? | Non. « guided » et « guided2 » sont moins bons que « standard » sur « dev ». « guided2 » l'est aussi sur « test » (génération seule : 0,15 contre 0,22 en single, 0,10 contre 0,30 en multi) ; 9 réponses sur 20 atteignent la limite de 512 tokens contre 2 (single), et 7 à 9 fonctions retombent sur le squelette contre 1 à 3. « standard » reste le prompt par défaut (section 5.9). | « dev » 10 fonctions, « test » 20 fonctions ; différence non démontrée (p = 0,07 à 0,45 selon le mode) |
| Réduire le contexte montré au modèle économise-t-il sans perdre en qualité ? | Non : environ −30 % de tokens d'entrée (−14 % à −23 % au total) mais le score de détection baisse dans les deux modes (0,30 → 0,10 en single, 0,37 → 0,20 en multi). Contexte complet conservé (section 5.6). | 10 fonctions « dev », génération seule, non démontré (p ≥ 0,125) |
| La génération apporte-t-elle quelque chose par rapport au squelette seul + correction ? | Pas démontré. Avec le prompt standard, la génération + correction est devant (0,38 et 0,35 contre 0,23) ; avec guided2 elle est derrière (0,22 et 0,18 contre 0,27). Les deux variantes n'étant pas d'accord, on ne conclut pas. | 20 fonctions « test » : p = 0,34 et 0,45 (standard), p = 1,0 et 0,22 (guided2) |

La mesure finale sur les 20 fonctions « test » a été faite le 21 décembre, **une seule fois par variante** (section 5.9). Les autres lignes de ce tableau viennent des mesures « dev » et v1.

## 2. Ce qui est en place

- **Point d'entrée :** `run_pipeline(task, code, language, mode, llm, ...)` dans `agents/pipeline.py`. Les résultats sont renvoyés en JSON validé, avec les métriques (appels, tokens, latence) et la trace de chaque étape.
- **Agents :**
  - analyse (analyse statique par `ast`, qui reste la source des problèmes signalés) ;
  - génération de tests ;
  - **débogage** : relance les tests générés, renvoie l'erreur réelle de pytest au modèle et fait corriger les tests (2 tours maximum) ;
  - documentation ;
  - revue (verdict calculé de façon déterministe à partir des problèmes détectés) ;
  - **DevOps** : analyse un Dockerfile, un workflow GitHub Actions, un `requirements.txt` ou un journal CI avec des règles déterministes ; le modèle ne fait que résumer ; c'est un nœud LangGraph (un seul appel dans les deux modes) ; il produit une liste de contrôle avant déploiement ; il lit aussi le dépôt par MCP ; il est actif dans la CI sans modèle ; il n'exécute rien (section 5.8).
- **Contrôles statiques réels** (`static_checks.py`) : complexité cyclomatique (> 10), longueur de fonction (> 30 lignes), trop de paramètres (> 5), imbrication (> 4), `print`, `eval`/`exec`, `os.system`, `subprocess` avec `shell=True`, `pickle`/`marshal`, `yaml.load` sans `Loader`, `md5`/`sha1`, `except` nu, valeurs par défaut mutables, secrets écrits en dur.
- **Graphe LangGraph :** en `multi_agent`, seule la chaîne utile est exécutée. Pour `generate_tests` : analyse puis tests, l'analyse étant transmise à l'agent de tests. Un code invalide arrête le graphe dès l'analyse, sans appel au modèle.
- **Variantes de prompt :** `standard` (défaut), `guided`, `guided2` (essais négatifs, section 5.4). Le paramètre `prompt_variant` est optionnel : le backend de Fati ne change pas.
- **MCP :** serveur en lecture seule (`mcp_server.py`, `safe_fs.py`, avec les corrections de sécurité de Fati, C), client MCP et analyse de dépôt (`repo_analyzer.py`, qui passe par le même pipeline que le reste, donc par les filtres de sécurité).
- **Sécurité :**
  - masquage des secrets ;
  - filtre d'injection de prompt qui bloque les 10 attaques du jeu de Fati (`injection_cases.json`), y compris majuscules, caractères invisibles et Base64 ; deux niveaux : refus ferme si la phrase d'attaque apparaît nue, simple signal (journal, rappel dans le prompt, contrôle de la sortie) si elle est seulement citée entre guillemets, comme dans un code de sécurité (cas CTL-04, qui n'est plus refusé). Limite : un attaquant peut citer sa phrase pour n'obtenir qu'un signal ;
  - durcissement contre l'injection indirecte (`hardening.py`) : garde de sortie (un résumé réduit à un mot ou à un objet JSON est remplacé par un texte neutre et journalisé), `'''` neutralisé dans le code montré au modèle, rappel anti-injection ajouté aux prompts de revue et de documentation. Les prompts mesurés (analyse, génération de tests) sont inchangés. Mesuré par nous sur 14 cas avec un faux modèle qui obéit ; pas encore avec le vrai modèle (jeu de Fati à relancer) ;
  - code et résultats traités comme des données dans les prompts ;
  - exécution des tests générés dans un sous-processus avec délai et variables secrètes retirées (**pas un bac à sable complet**, voir section 7).
- **LLMOps :** prompts versionnés (`PROMPT_VERSION = "v1.8"`), journal JSONL (`logs/agent_traces.jsonl`) alimenté par le pipeline à chaque étape, avec l'empreinte du code (jamais le code lui-même). Un test fige les prompts du protocole Q3 par empreinte pour que les résultats restent valides.
- **CI :** GitHub Actions (Python 3.11) installe `agents/requirements.txt`, lance Ruff puis pytest. Coche verte sur le dernier commit.

## 3. Reproductibilité

**Tests :** 330 passent, 1 est ignoré (liens symboliques sous Windows), Ruff sans erreur (machine de développement, 21 décembre ; CI verte sur `32935ec`). Fati a obtenu le même résultat (330 passed, 1 skipped) sous Python 3.10.11 sur ce commit.

**Versions figées (`agents/requirements.txt`) :** `langgraph==0.2.76`, `mcp==1.30.0`, `pydantic==2.14.4`, `pytest==9.2.0` ; `ruff==0.17.6` dans le workflow.

**Modèle pour toutes les mesures :** Qwen2.5-Coder-1.5B-Instruct + Run 1 de A (SHA-256 `02ec1511…`), bf16, adaptateur fusionné, décodage glouton, 512 tokens maximum, Kaggle Tesla T4, via le backend `qwen_run1.py` de B (commit `a6e3907`). Avant chaque mesure, le modèle doit redonner les réponses de référence de A (contrôle de A sur les 10 prompts du protocole : 10/10 réponses identiques à la référence, et 15/15 sur P1 à P15, sans message système ; notre contrôle dans les notebooks porte sur les 7 prompts de la référence présents dans `benchmarking/prompts.json` (P1, P2, P7, P9, P10, P13, P14) : 7/7). **A a confirmé le 15 décembre que le Run 1 (SHA-256 `02ec1511…`) est l'adaptateur final** : aucun autre entraînement n'est prévu, les runs 2A et 3 sont refusés. Attention : le backend `qwen_lora` charge le modèle en 4 bits (NF4) même avec `precision="fp16"` ; les anciennes mesures Q3 faites ainsi sont abandonnées.

**Environnement Kaggle :** les runs « guided » et « guided2 » sur « dev » et les deux runs « test » ont tourné avec `langgraph 1.2.17`, `langchain-core 1.7.0`, `pydantic 2.14.1`, `pytest 8.4.2`, `mcp 1.30.0`, `peft 0.21.2`, `torch 2.11.0+cu130`, `transformers 5.20.2`. Les versions Kaggle des runs précédents n'ont **pas été enregistrées** (image Kaggle par défaut). Les tests locaux et la CI utilisent `langgraph 0.2.76`.

**Notebooks Kaggle** (un notebook par expérience, « Save Version » fait au moment de la mesure) :

| Expérience | Notebook | Commit | Lien |
|---|---|---|---|
| Q3 (v1) | `Q3_Final_Experiment_Run1` | `2af0e98` | https://www.kaggle.com/code/ikramehouzane/q3-final-experiment-run1 |
| Q4 | `Q4_Repair_Run1` | `5eec034` | https://www.kaggle.com/code/ikramehouzane/q4-repair-run1 |
| v2 « dev », prompt standard | `Q3v2_dev_Run1` | `a1530b4` | https://www.kaggle.com/code/ikramehouzane/q3v2-dev-run1 |
| v2 « dev », prompt guided | `Q3v2_dev_guided_Run1_7e5e…` (Save & Run All) | `7e5e50f` | https://www.kaggle.com/code/ikramehouzane/q3v2-dev-guided-run1?scriptVersionId=381694524 |
| v2 « dev », prompt guided2 | `Q3v2_dev_guided2_Run1` (Quick Version) | `721fad8`, reproduit sur `7893a84` | https://www.kaggle.com/code/ikramehouzane/q3v2-dev-guided-run1?scriptVersionId=381830278 |
| v2 « dev », ablation du contexte (full, reduced, reduced_doc) | `Q3v2_dev_ablation_Run1` | `6c99ab5` | [Notebook Kaggle](https://www.kaggle.com/code/ikramehouzane/q3v2-dev-ablation-contexte-run1) |
| v2 « test », prompt standard (mesure finale) | `Q3v2_test_standard_Run1` | `44c5a86` | https://www.kaggle.com/code/ikramehouzane/q3v2-test-standard-run1 |
| v2 « test », prompt guided2 (mesure finale) | `Q3v2_test_guided2_Run1` | `44c5a86` | https://www.kaggle.com/code/ikramehouzane/q3v2-test-guided2-run1 |

**Les runs « guided » et « guided2 » sont deux versions du même notebook Kaggle** (`q3v2-dev-guided-run1`). Le lien court ouvre toujours la dernière version (guided2) : utiliser les liens avec `scriptVersionId`, un par version.
- « guided » : version `Q3v2_dev_guided_Run1_7e5e…`, *Save & Run All*, 15 min 59 s, commit `7e5e50f`.
- « guided2 » : version `Q3v2_dev_guided2_Run1`, *Quick Version* de l'exécution interactive (les 10 s affichées sont la durée de la sauvegarde, pas celle du calcul). Le notebook a cloné `7893a84`, dont le code `agents/`, `llm/` et `models/` est identique à `721fad8` (seuls changent `PREREGISTRATION_AGENTS_V2.md` et `v2_dev_guided2.json`). Les scores et les tokens sont **identiques** à ceux du premier run sur `721fad8` ; seule la latence varie de moins d'une seconde.
- Une version annulée (`…guided2_Run1_721f…`, « Cancelled after 0 seconds ») figure dans l'historique : elle est vide, à ignorer.

## 4. Protocole

- **v1** (`PROBLEMS` dans `evaluate_quality.py`) : 10 fonctions d'une ligne, un bug chacune. Gardé tel quel : c'est le premier essai.
- **v2** (`eval_set_v2.py`) : 30 fonctions réalistes (branches, exceptions, chaînes, listes, dictionnaires, deux classes) avec docstring, et **3 versions buggées chacune** (90 bugs). Des tests écrits à la main prouvent que chaque bug est détectable. Le jeu est séparé en **« dev »** (10 fonctions, pour régler) et **« test »** (20 fonctions, à lancer **une seule fois**, le script refuse de relancer).
- **Mesure :** un test est jugé sur le **score de détection** (part des 3 bugs détectés, 0 s'il échoue sur le code correct). Le nombre de tests qui passent seul ne mesure pas la qualité : un test avec une seule assertion passe mais détecte peu. Intervalles de confiance à 95 % (Wilson) et test des signes pour comparer deux modes.
- **Pré-enregistrement :** [PREREGISTRATION_AGENTS_V2.md](PREREGISTRATION_AGENTS_V2.md), écrit avant le run « guided », avec deux amendements datés écrits après avoir vu les résultats (l'historique Git en fait foi).

- E2 (contexte complet contre réduit, mesurée par A). Sur 20 fonctions, le contexte réduit (signatures seules) économise 10 à 41 % des tokens d'entrée. Il dégrade nettement l'analyse (0,90 à 0,33) et la documentation (0,60 à 0,10). Il n'est retenu que pour la revue (0,38 à 0,30, p = 0,51), où la qualité est faible dans les deux cas. Pour le débogage, le gain est trop faible (-10 %).
Limites : notation faite par un assistant IA et non manuellement (écart au protocole), pas entièrement en aveugle ; petit échantillon de fonctions courtes ; une seule exécution. L'absence de différence significative ne prouve pas l'équivalence.

## 5. Résultats

### 5.1 Q3 (v1) : un agent ou plusieurs ?

Génération de tests sur 10 fonctions fixes. Un fichier est **valide** s'il passe sur le code correct et échoue sur une version buggée. Commit `2af0e98`, prompts v1.2.

| Mode | Passe sur le code correct | Valide | Appels | Tokens entrée | Tokens sortie | Latence (s) |
|---|---|---|---|---|---|---|
| Squelette seul (sans modèle) | 4/10 | 0/10 | 0 | 0 | 0 | non mesurée |
| Single-agent | 6/10 | 6/10 | 1 | 188,5 | 108,0 | 5,9 |
| Multi-agent | 6/10 | 6/10 | 2 | 467,8 | 277,4 | 15,2 |

(Tokens et latence : moyennes par fonction.) Valide dans les deux modes : `addition`, `est_pair`, `maximum`, `somme_liste` ; en single seulement : `compte_voyelles`, `moyenne` ; en multi seulement : `factorielle`, `compte_mots` ; dans aucun : `inverse_chaine`, `est_palindrome`.

**Conclusion :** sur ce jeu, le multi-agent n'améliore pas la qualité (6/10 contre 6/10) pour environ 2,6 fois plus de latence. Les échecs viennent d'attentes fausses écrites par le modèle (exemple : 13 mots pour « Bonjour tout le monde »). **Limite :** la consigne « ne pas réécrire les fonctions » (v1.2) a été ajoutée après une première mesure sur ces mêmes fonctions. Données : [q3_quality.json](data/q3_quality.json).

### 5.2 Q4 : la boucle de correction (v1)

Expérience ajoutée **après** Q3, sur les mêmes 10 fonctions, donc sur des échecs déjà connus. Prompt v1.4, 2 tours au plus, commit `5eec034`. Prompt et nombre de tours fixés avant l'exécution.

| Mode | Valides avant → après | Appels en plus | Tokens en plus (entrée / sortie) | Temps en plus |
|---|---|---|---|---|
| Single-agent | 6 → 8 | 6 | 3025 / 533 | 29,2 s |
| Multi-agent | 6 → 8 | 6 | 3870 / 988 | 52,2 s |

Dans chaque mode, 2 fichiers sur 4 en échec ont été réparés. **Les 4 réparations réussies consistent à supprimer l'assertion fautive** : le modèle n'a jamais corrigé une valeur attendue (13 mots, moyenne 3,0). La couverture est de 100 % partout (fonctions trop courtes) : elle ne départage rien. Données : [q4_repair.json](data/q4_repair.json).

### 5.3 Jeu v2, partie « dev » (prompt standard)

10 fonctions, 30 bugs, commit `a1530b4`.

| Mode | Passent sur le code correct | Détectent les 3 bugs | Score de détection moyen | Appels | Tokens entrée / sortie | Latence (s) |
|---|---|---|---|---|---|---|
| Squelette seul | 4/10 | 0/10 | 0,03 | 0 | n/a | n/a |
| Single-agent | 6/10 | 0/10 | 0,30 | 1 | 281,4 / 191,9 | 9,4 |
| Multi-agent | 7/10 (dont 1 squelette conservé) | 2/10 | 0,37 | 2 | 679,6 / 376,8 | 18,5 |
| Single + correction | 6/10 | 0/10 | 0,30 | +8 au total | +6654 tokens | +79,3 s |
| Multi + correction | 8/10 | 2/10 | 0,40 | +5 au total | +5401 tokens | +76,3 s |

Par fonction, single fait mieux 1 fois, multi 2 fois, 7 égalités : test des signes **p = 1,0, différence non démontrée**. Les tests réellement écrits par le modèle passent 6 fois sur 10 dans les deux modes (le 7e du multi est un squelette qui passe sans rien détecter). Causes d'échec : valeurs attendues fausses et exceptions inventées. Données : [v2_dev.json](data/v2_dev.json).

### 5.4 Prompts « guided » et « guided2 » : essais négatifs

« guided » remplace le squelette par six règles et des faits calculés par analyse statique (exceptions levées, nombre de conditions et de boucles). « guided2 » est l'unique révision prévue au pré-enregistrement (ne pas recopier la fonction, au plus 8 assertions). Génération seule sur « dev » :

| Prompt | Single : passent / score | Multi : passent / score | Réponses coupées à 512 tokens |
|---|---|---|---|
| standard | 6/10 / 0,30 | 7/10 / 0,37 | 1 sur 20 |
| guided (`7e5e50f`) | 3/10 / 0,20 | 3/10 / 0,13 | 6 sur 20 |
| guided2 (`721fad8`) | 3/10 / 0,10 | 2/10 / 0,03 | 10 sur 20 |

Aucune différence n'est démontrée (p entre 0,06 et 0,69), mais la règle de décision fixée à l'avance conduit à garder **« standard »**. Le modèle de 1,5 milliard de paramètres recopie la fonction (17 réponses sur 20 avec « guided2 ») malgré la consigne contraire, et ses réponses sont coupées. Hypothèse non testée : le squelette du prompt standard ancre le format de la réponse. Après correction, les scores de « guided » (0,43 et 0,43) et « guided2 » (0,33 et 0,47) sont proches de ceux de « standard » (0,30 et 0,40) : ces gains viennent surtout de la boucle de correction qui réécrit les tests à partir du squelette, pas du prompt. **Deux lectures de la règle de décision** (génération seule, ou avec correction) donneraient des verdicts opposés ; la première a été retenue après avoir vu les chiffres (amendement 1). Données : [v2_dev_guided.json](data/v2_dev_guided.json), [v2_dev_guided2.json](data/v2_dev_guided2.json).

### 5.5 Bras de contrôle : squelette + correction, sans génération

| Bras | Passent sur le code correct | Détectent les 3 bugs | Score de détection moyen | Appels | Temps |
|---|---|---|---|---|---|
| Squelette + correction | 9/10 | 1/10 | 0,23 | 7 | 45,9 s |

Ce bras sert à savoir si l'appel de génération apporte quelque chose. Face à « standard » (0,30 en single, 0,40 en multi, après correction), la génération apporterait +0,07 à +0,17 de score pour environ 4 à 6 fois plus de temps. **Non démontré** avec 10 fonctions. Ses tests ont souvent une seule assertion : ils passent (9/10) mais détectent peu.

### 5.6 Ablation « contexte complet contre réduit » (génération de tests)

Protocole pré-enregistré **avant** le run (section « Ablation du contexte » de `PREREGISTRATION_AGENTS_V2.md`). Run : commit `6c99ab5`, prompts « standard » (`e2b99169406f`), code des réductions `b1780d0570f6`, Run 1 en bf16 (contrôle 7/7), `langgraph 1.2.17` sur Kaggle, 10 fonctions de « dev », génération seule (pas de boucle de correction). Le bras `full` reproduit les scores de `v2_dev.json` (contrôle d'intégrité réussi). Fichiers : `v2_dev_ctx_full.json`, `v2_dev_ctx_reduced.json`, `v2_dev_ctx_reduced_doc.json`.

| Contexte | Mode | Passent sur le code correct | Détectent les 3 bugs | Score de détection moyen | Tokens d'entrée | Tokens entrée + sortie | Latence |
|---|---|---|---|---|---|---|---|
| `full` (code complet) | single | 6/10 | 0/10 | 0,30 | 281,4 | 473,3 | 9,4 s |
| `full` | multi | 7/10 | 2/10 | 0,37 | 679,6 | 1056,4 | 18,5 s |
| `reduced` (signatures seules) | single | 3/10 | 0/10 | 0,10 | 197,0 (−30,0 %) | 406,4 (−14,1 %) | 10,1 s (+7 %) |
| `reduced` | multi | 3/10 | 1/10 | 0,20 | 482,9 (−28,9 %) | 818,1 (−22,6 %) | 16,3 s (−12 %) |
| `reduced_doc` (signatures + docstrings) | single | 3/10 | 0/10 | 0,10 | 232,6 (−17,3 %) | 458,5 (−3,1 %) | 10,9 s (+16 %) |
| `reduced_doc` | multi | 4/10 | 1/10 | 0,17 | 605,6 (−10,9 %) | 960,7 (−9,1 %) | 17,4 s (−6 %) |

Comparaison par paires avec `full` (score de détection par fonction, test des signes) :

| Contexte | Mode | Meilleur que `full` | Moins bon | Égalités | p |
|---|---|---|---|---|---|
| `reduced` | single | 0 | 4 | 6 | 0,125 |
| `reduced` | multi | 1 | 4 | 5 | 0,375 |
| `reduced_doc` | single | 0 | 3 | 7 | 0,25 |
| `reduced_doc` | multi | 0 | 3 | 7 | 0,25 |

**Hypothèses pré-enregistrées.** H1 (le contexte réduit baisse le score) : observée dans le sens, dans les deux modes, mais **non démontrée** (p ≥ 0,125 avec 10 fonctions). H2 (il baisse les tokens d'entrée) : confirmée, environ −30 %. H3 (`reduced_doc` retrouve une partie du score perdu) : **non confirmée** (0,10 contre 0,10 en single ; 0,17 contre 0,20 en multi).

**Décision (règle pré-enregistrée).** `reduced` aurait été un « mode économique optionnel » seulement si son score n'était pas inférieur à `full` dans les deux modes. Il est inférieur dans les deux : **il n'est pas retenu, `full` reste le contexte par défaut.** Le résultat de `reduced_doc` ne change pas ce défaut.

**Lecture, avec ce qui est observé dans les fichiers :**
- **L'économie est plus petite que le « −30 % » d'entrée.** Les tokens de sortie ne baissent pas (en single : 191,9 → 209,4), car le modèle recopie dans le test une fonction qu'il invente. Cette copie ne fausse pas la mesure (le code visé est placé après les tests et la remplace), mais elle coûte des tokens. Au total, entrée et sortie : −14 % en single, −23 % en multi. La latence ne baisse pas de façon fiable (+7 % en single, −12 % en multi).
- **Sans le corps de la fonction, le modèle invente son comportement.** Exemples : `fizzbuzz(1) == 1` alors que la fonction renvoie `"1"` ; une version récursive inventée de `somme_chiffres` (`n + somme_chiffres(n-1)`) avec `somme_chiffres(5) == 15` ; `capitaliser_mots` inventée comme `phrase.upper()`. En single, 6 fonctions avaient un score de détection non nul avec `full`, contre 2 avec `reduced` (`compter_occurrences`, `Pile`).
- **La docstring seule ne suffit pas.** Avec `reduced_doc`, le test de `clamp` attend une `ValueError` pour `clamp(10, 11, 12)`, alors que la docstring dit « Lève ValueError si bas > haut ».
- **Résultats non monotones.** En multi, `fusionner_intervalles` passe de 0,33 (`full`) à 1,00 (`reduced`) et `moyenne_ponderee` de 1,00 à 0. Avec 10 fonctions, le hasard d'une réponse pèse beaucoup.
- **Réponses coupées.** Une réponse en single est coupée à 512 tokens puis remplacée par le squelette, dans `reduced` (`est_bissextile`) et dans `reduced_doc` (`moyenne_ponderee`) ; aucune avec `full`.

**Ce que l'ablation ne dit pas.** Seule la génération de tests est mesurée ; une seule façon de réduire le contexte (signatures) ; un modèle, un décodage déterministe (aucune variabilité mesurée) ; jeu « dev » de 10 fonctions courtes écrites par nous. L'analyse statique voit toujours le code complet.

**Lien avec le travail de A.** A a pré-enregistré l'expérience E2 (`PREREGISTRATION_E2_AGENTS.md`) et l'a réalisée ensuite pour les quatre agents (section 5.10). Cette ablation-ci reste limitée à la génération de tests ; le rapport doit citer l'E2 de A comme mesure principale de la réduction de contexte par agent, et cette section comme une mesure complémentaire sur un autre agent. Son E1 (optimisation du prompt côté sortie) porte sur d'autres tâches.

### 5.7 Ce qu'on peut écrire dans le rapport, et ce qu'il faut éviter

- **À écrire :** « Sur nos jeux de 10 fonctions, nous n'observons pas de gain de qualité démontré du multi-agent, pour un coût environ double. »
- **À écrire :** « La boucle de correction sauve des tests illisibles ou faux, mais elle supprime souvent l'assertion fautive plutôt que de corriger la valeur attendue. »
- **À écrire :** « Sur 10 fonctions, réduire le contexte aux signatures a économisé environ 30 % des tokens d'entrée (14 à 23 % au total) mais a fait baisser le score de détection dans les deux modes ; la différence n'est pas démontrée (p ≥ 0,125). Nous gardons le contexte complet. »
- **À écrire (mesure finale) :** « Sur 20 fonctions jamais utilisées pour régler, avec le prompt standard, la génération de tests avec correction détecte en moyenne 0,38 des 3 bugs (single) et 0,35 (multi), contre 0,23 pour un squelette corrigé ; la différence n'est pas démontrée (p = 0,34 et 0,45). Aucune différence démontrée entre single et multi (p = 0,45). Le prompt guided2 est moins bon que standard. »
- **À écrire :** « Les tests générés par un modèle de 1,5 milliard de paramètres échouent surtout parce que la valeur attendue est fausse (8 échecs sur 12 en single, 7 sur 9 en multi) : ils servent d'ébauche à relire, pas de filet de sécurité. »
- **À éviter :** « la génération est meilleure que le squelette » (le contraire est observé avec guided2), « guided2 est démontré moins bon » (p = 0,07 à 0,45), ou comparer les coûts de deux sessions différentes.
- **À éviter :** « le multi-agent ne sert à rien », « le modèle réussit X % des tests » (sans l'intervalle de confiance), « le contexte réduit économise 30 % » (sans préciser que c'est l'entrée seule), ou toute généralisation hors de ces fonctions courtes écrites par nous.

### 5.8 Agent DevOps : validation et observations

**Validation sur cas écrits à la main** (`agents/devops_eval_set.py`, résultats dans `app/docs/data/devops_eval.json`) : 56 cas (Dockerfile 19, workflow 19, requirements 10, journaux 8 ; 14 cas propres ou piégeux sans problème attendu), 45 problèmes attendus, 45 trouvés, 0 en trop, 0 manqué ; 4 textes non DevOps sur 4 rejetés. Cette validation a trouvé un défaut réel pendant la construction (les lignes `##[error]` d'un journal GitHub étaient prises pour des commentaires), corrigé. **Limite :** les cas et les règles ont le même auteur, donc 1,0 ne dit rien sur les fichiers réels.

**Observations sur les fichiers du dépôt** (lus sur les branches `backend`, `feature/llm-client` et `feature/agents-langgraph` les 13 et 14 décembre, avec `python -m agents.devops --fail-on low`). Ce sont des observations, pas des reproches : elles n'ont pas été discutées avec les auteurs des fichiers, et les numéros de ligne changent quand les fichiers changent.

| Fichier | Constats | Nature |
|---|---|---|
| `Backend/Dockerfile`, `Backend/sandbox_image/Dockerfile` | 0 | `USER`, `HEALTHCHECK` et installations sans cache vérifiés à la main sur le premier |
| `agents/requirements.txt` | 0 | versions figées |
| `Backend/requirements.txt` | 5 (RQ001) | bornes `>=` au lieu de versions figées |
| `benchmarking/requirements.txt`, `models/requirements.txt` | 5 chacun (RQ001) | versions non figées (le fichier de benchmarking précise lui-même qu'il faudra les figer) |
| `requirements.txt` (racine, branche `feature/agents-langgraph`) | 4 (RQ001) | aucune version ; fichier à figer ou à supprimer s'il ne sert plus |
| `.github/workflows/agents-ci.yml` | 5 | pas de `permissions:`, pas de `timeout-minutes`, `ubuntu-latest`, 2 actions fixées par étiquette |
| `.github/workflows/ci.yml` (branche `backend`) | 11 | `ubuntu-latest`, 7 actions fixées par étiquette, `pip install bandit pip-audit` sans version, 2 `continue-on-error` (voulus, expliqués dans le fichier) |

À retenir pour le rapport : la règle du groupe est de figer les versions dans `requirements.txt` ; quatre fichiers ne la respectent pas encore. La gravité des constats sur les actions fixées par étiquette est « faible » (actions officielles) et celle des versions non figées « moyenne » ; aucun constat de gravité haute sur ces fichiers.

### 5.9 Mesure finale sur « test » (20 fonctions, une seule exécution par variante)

Protocole pré-enregistré **avant** le run (section « Mesure finale sur "test" » de `PREREGISTRATION_AGENTS_V2.md`). Run : commit `44c5a86` (le code de `agents/` est identique à celui de `32935ec`, dont la CI est verte ; seul le `.gitignore` change entre les deux), Run 1 en bf16, contrôle 7/7, contexte `full`, `evaluate_final(llm, variante)`, un notebook par variante. `python -m agents.provenance` affiche ✅ pour les deux fichiers (`app/docs/data/v2_test.json` et `app/docs/data/v2_test_guided2.json`). Prompts : `e2b99169406f` (standard), `088fe81c0181` (guided2). 20 fonctions, 60 bugs.

**Prompt standard** (`v2_test.json`) : intervalles de confiance à 95 % entre crochets.

| Bras | Passe sur le code correct | Détecte les 3 bugs | Score de détection moyen |
|---|---|---|---|
| squelette sans modèle | 7/20 | 0/20 [0–16 %] | 0,05 |
| single-agent | 7/20 | 2/20 [3–30 %] | 0,22 |
| single-agent + correction | 11/20 | 4/20 [8–42 %] | 0,38 |
| multi-agent | 9/20 | 2/20 [3–30 %] | 0,30 |
| multi-agent + correction | 10/20 | 3/20 [5–36 %] | 0,35 |
| squelette + correction (sans génération) | 13/20 | 2/20 [3–30 %] | 0,23 |

**Prompt guided2** (`v2_test_guided2.json`) :

| Bras | Passe sur le code correct | Détecte les 3 bugs | Score de détection moyen |
|---|---|---|---|
| squelette sans modèle | 7/20 | 0/20 [0–16 %] | 0,05 |
| single-agent | 6/20 | 2/20 [3–30 %] | 0,15 |
| single-agent + correction | 8/20 | 3/20 [5–36 %] | 0,22 |
| multi-agent | 4/20 | 2/20 [3–30 %] | 0,10 |
| multi-agent + correction | 7/20 | 2/20 [3–30 %] | 0,18 |
| squelette + correction (sans génération) | 14/20 | 2/20 [3–30 %] | 0,27 |

**Réponses aux trois questions pré-enregistrées** (test des signes par fonction, p non corrigés pour les comparaisons multiples) :

- **Q1. Single ou multi ?** Génération seule, standard : single meilleur sur 2 fonctions, multi sur 5, 13 égalités, p = 0,45 (0,22 contre 0,30). Avec guided2 : 2 contre 0, 18 égalités, p = 0,5 (0,15 contre 0,10). **Aucune différence démontrée**, et la direction change d'une variante à l'autre. Le multi coûte plus : latence de génération 19,4 s contre 11,9 s (standard) et 26,0 s contre 18,6 s (guided2) ; tokens d'entrée 661 contre 283 et 825 contre 447.
- **Q2. La génération apporte-t-elle quelque chose ?** Génération + correction contre squelette + correction : standard, single 0,38 contre 0,23 (génération meilleure 7 fois, squelette 3, p = 0,34), multi 0,35 contre 0,23 (5 contre 2, p = 0,45) ; guided2, single 0,22 contre 0,27 (3 contre 3, p = 1,0), multi 0,18 contre 0,27 (1 contre 5, p = 0,22). **Non démontré** ; l'hypothèse de départ (la génération est supérieure) n'est pas confirmée de façon cohérente.
- **Q3. « guided2 » est-il meilleur que « standard » ?** Règle d'origine : retenu seulement si son score est supérieur dans les deux modes et si ses tests passants ne baissent pas. En génération seule, guided2 est **inférieur dans les deux modes** (single 0,15 contre 0,22 ; multi 0,10 contre 0,30) et ses tests passants baissent (6 contre 7 ; 4 contre 9). **Non retenu : « standard » reste le prompt par défaut.** La différence n'est pas démontrée statistiquement (génération seule : standard meilleur 5 fois contre 2, p = 0,45, en single ; 7 contre 1, p = 0,07, en multi) mais elle ne va jamais dans le sens de guided2.

**Boucle de correction.** Standard : single 4 fonctions améliorées, aucune dégradée (p = 0,125) ; multi 1 améliorée (p = 1,0) ; squelette + correction 6 réparées. Guided2 : single 2 améliorées, multi 3. Coût en plus par exécution complète (20 fonctions, standard) : single +23 appels, +24 360 tokens, +287 s ; multi +20 appels, +22 158 tokens, +293 s ; squelette + correction +18 appels, +14 682 tokens, +190 s.

**Pourquoi les tests échouent.** Parmi les tests générés par le modèle qui échouent sur le code correct, l'erreur la plus fréquente est une **valeur attendue fausse** (standard : 8 sur 12 en single, 7 sur 9 en multi ; guided2 : 5 sur 9 dans les deux modes), classée d'après la ligne d'erreur de pytest. Les autres cas sont des appels faux ou des exceptions inventées, une erreur de nom ou de syntaxe, et des cas non classés. Avec guided2, le modèle produit des réponses plus longues : en single, 9 fonctions sur 20 atteignent la limite de 512 tokens (2 avec standard), et le pipeline retombe sur le squelette pour 7 fonctions en single et 9 en multi (1 et 3 avec standard). Ce lien entre longueur et réponses inutilisables est cohérent avec les données mais n'a pas été vérifié réponse par réponse.

**Coût estimé par fonction** (`agents/cost.py`, 0,35 $/h, hypothèse non sourcée ; à comparer seulement à l'intérieur d'une même session) :

| Bras | Standard : génération | Standard : avec correction | Guided2 : génération | Guided2 : avec correction |
|---|---|---|---|---|
| single-agent | 0,00116 $ (11,9 s) | 0,00256 $ (26,3 s) | 0,00181 $ (18,6 s) | 0,00347 $ (35,6 s) |
| multi-agent | 0,00189 $ (19,4 s) | 0,00331 $ (34,1 s) | 0,00253 $ (26,0 s) | 0,00457 $ (47,0 s) |
| squelette + correction | | 0,00093 $ (9,5 s) | | 0,00093 $ (9,5 s) |

Les écarts de coût entre standard et guided2 viennent surtout des réponses plus longues (tokens de sortie moyens en single : 375 contre 250), un chiffre qui ne dépend pas de la session.

**Bruit entre sessions.** Le bras « squelette + correction » exécute le même code et les mêmes prompts dans les deux runs (il ne dépend pas de la variante de prompt). Il a donné 13/20 puis 14/20 et 0,233 puis 0,267 : une fonction sur 20 diffère (`chiffre_cesar`, non réparée puis réparée). Une différence d'une fonction (environ 0,03 à 0,05 de score moyen) entre deux runs est donc dans le bruit observé ; la cause n'a pas été étudiée (non-déterminisme du GPU ou autre).

**Comparaison avec « dev » (prompt standard).** Les résultats sur « test » sont plus bas : single 7/20 (35 %) contre 6/10 (60 %) de tests passant sur le code correct et score 0,22 contre 0,30 ; multi 9/20 contre 7/10 et 0,30 contre 0,37. Les intervalles de confiance se recouvrent largement ; la cause n'est pas établie.

**Limites de cette mesure.** 20 fonctions courtes écrites par nous, un modèle, un décodage glouton, une exécution par variante, les tests générés pour du code Python seulement ; six comparaisons sans correction pour les tests multiples. Les causes d'échec sont classées automatiquement d'après la sortie de pytest (une partie reste « non classée »).

### 5.10 Réduction du contexte pour les autres agents : E2 (A) et vérification des tokens (D)

**Mesure principale : E2, réalisée par A** (`agents/evaluate_e2.py`, protocole `PREREGISTRATION_E2_AGENTS.md`, résultats `app/docs/data/e2/resultats.md`, données brutes `raw.json`, notation `notation_aveugle.csv`). Contexte complet (F) contre contexte réduit (R, signatures seules), 20 fonctions (13 pour le débogage).

| Agent | Tokens F → R | Entrée | Score F → R | p | Réduit retenu ? |
|---|---|---|---|---|---|
| analyse | 226 → 134 | −41 % | 0,90 → 0,33 | 0,000 | non |
| revue | 237 → 145 | −39 % | 0,38 → 0,30 | 0,508 | oui (qualité faible dans les deux cas) |
| documentation | 194 → 141 | −27 % | 0,60 → 0,10 | 0,000 | non |
| débogage | 1206 → 1085 | −10 % | 0,26 → 0,15 | 0,500 | non (gain trop faible) |

Limites (écrites par A) : notation faite par un assistant IA et non manuellement, pas entièrement en aveugle ; petit échantillon de fonctions courtes ; une seule exécution. L'absence de différence significative ne prouve pas l'équivalence.

**Vérification indépendante des tokens (D)** : `agents/evaluate_context.py` (tests : `test_evaluate_context.py`), résultats `app/docs/data/context_agents.md` (fichier généré) et `context_agents_notes.md` (lecture). Mêmes 20 fonctions « test », prompts standard, Run 1 en bf16, Kaggle T4 ([notebook](https://www.kaggle.com/code/ikramehouzane/slm-se-agents-contexte-et-detection-bugs)). Cette mesure ne note pas la qualité.

| Agent | Tokens entrée F → R | Tokens sortie F → R | Latence F → R (ms) | Nom inconnu F → R |
|---|---|---|---|---|
| analyse | 225,7 → 134,2 | 101,3 → 72,3 | 5402 → 3751 | 0/20 → 2/20 |
| revue | 236,7 → 145,2 | 112,8 → 80,5 | 5808 → 4102 | 0/20 → 1/20 |
| documentation | 194,0 → 141,2 | 182,5 → 244,1 | 9149 → 12270 | 0/20 → 2/20 |

- Les tokens d'entrée de A et les miens sont **identiques** (226 → 134, 237 → 145, 194 → 141) : deux mesures indépendantes concordent sur ce point.
- Pour la documentation, la sortie s'allonge : tokens totaux +2 %, latence +34 %. L'économie sur l'entrée ne se traduit donc pas par un gain.
- Après vérification manuelle des « noms inconnus » (trois faux positifs écartés : `sort`, `max1`, `max2`), il reste un cas par agent en contexte réduit et aucun en contexte complet. Observation faite après coup, non pré-enregistrée : en contexte réduit, la documentation ajoute des fonctions inexistantes dans 5 cas sur 20, contre 0 sur 20 en complet.
- Défaut connu du script : la ligne « Modèle » du fichier généré est vide (le nom n'a pas été enregistré) ; le modèle est celui du journal de chargement (Run 1, bf16).

### 5.11 Détection de bugs : précision, rappel, F1

`agents/evaluate_bug_detection.py` (tests : `test_evaluate_bug_detection.py`), résultats `app/docs/data/bug_detection.md` et `.json`, notation `bug_detection_notes.csv`, lecture `bug_detection_analyse.md`. 40 codes (20 avec un bug injecté, 20 corrects), Run 1 en bf16, Kaggle T4.

| Méthode | Précision | Rappel | F1 | VP | FP | FN | VN |
|---|---|---|---|---|---|---|---|
| analyse statique | 0,0 % | 0,0 % | 0,0 % | 0 | 0 | 20 | 20 |
| détecteur (modèle) | 0,0 % | 0,0 % | 0,0 % | 0 | 0 | 20 | 20 |
| combiné | 0,0 % | 0,0 % | 0,0 % | 0 | 0 | 20 | 20 |
| agent d'analyse (noté à la main) | 0,0 % | 0,0 % | 0,0 % | 0 | 0 | 20 | 20 |
| référence « toujours bug » | 50,0 % | 100,0 % | 66,7 % | 20 | 20 | 0 | 0 |

**Résultat négatif, à écrire tel quel :** le modèle répond « CORRECT » aux 40 codes, donc sous la référence triviale. L'analyse statique ne vise pas les erreurs de logique : son score nul est attendu. Le prompt n'a pas été modifié après avoir vu ces résultats. Limites : un seul prompt, un seul lancement, 20 fonctions courtes, bugs injectés. **La notation de l'agent d'analyse (les 40 lignes à 0) a été faite par un assistant IA qui connaissait les bonnes réponses : elle n'est pas à l'aveugle** (le tableau généré dit « noté à la main »). Certaines réponses décrivent la docstring et non ce que fait le code.

### 5.12 Couverture et taux d'échec des tests générés (jeu « test », commit `44c5a86`)

`agents/results_analysis.py` (tests : `test_results_analysis.py`) relit `v2_test.json` et `v2_test_guided2.json` ; sorties `v2_test_analysis.json` et `v2_test_guided2_analysis.json`. Couverture moyenne (lignes) des seuls fichiers qui passent sur le code correct ; « taux d'échec » = part des 20 fichiers qui échouent sur le code correct.

| Prompt standard | Passent (sur 20) | Taux d'échec | Couverture moyenne |
|---|---|---|---|
| squelette seul | 7 | 65 % | 61,1 % (n = 7) |
| single, avant correction | 7 | 65 % | 94,6 % (n = 7) |
| single, après correction | 11 | 45 % | 95,6 % (n = 11) |
| multi, avant correction | 9 | 55 % | 95,2 % (n = 9) |
| multi, après correction | 10 | 50 % | 95,7 % (n = 10) |
| squelette + correction | 13 | 35 % | 78,3 % (n = 13) |

La couverture est élevée mais elle ne se calcule que sur les fichiers qui passent : une couverture haute ne prouve pas que les assertions sont justes (cause d'échec la plus fréquente : valeur attendue fausse). Pour « guided2 », même lecture dans `v2_test_guided2_analysis.json` (single : 6/20 avant correction, 8/20 après).

### 5.13 Maintenabilité et dette technique

`agents/maintainability.py` (radon, module séparé pour ne pas toucher au code figé ; tests : `test_maintainability.py`), résultat `docs/resultats/maintenabilite.md` et `.json`. Sur tout le dépôt : 133 fichiers Python, 10 476 lignes, indice de maintenabilité moyen 65,1/100, rangs A/B/C = 131/2/0, 54 signaux de dette (fonctions trop complexes ou trop longues, par exemple).

Le fichier le plus faible est `agents/devops_checks.py` (indice 9,9, complexité maximale 50, 7 signaux) : c'est un ensemble de règles en motifs de texte, difficile à découper sans les perdre. `agents/pipeline.py` (complexité 32) est un fichier figé par la mesure finale. Ces deux fichiers sont des dettes assumées, pas corrigées. L'indice est un indicateur de radon, pas une mesure de la qualité du code.

### 5.14 MCP étendu et tests d'intégration, de régression et d'API

**MCP (9 outils, tous en lecture seule)** : `read_file`, `list_files`, `git_log`, `changed_files`, `search_documentation` (`repo_info.py`), `test_inventory`, `db_schema` (base SQLite), `devops_check`, `issues` (`dev_tools.py`). Tests : `test_repo_info.py`, `test_dev_tools.py`. Les sorties de texte libre (messages de commit, documentation) passent par `mask_free_text` (`safe_fs.py`), car le filtre de secrets de `security.py` est ancré en début de ligne et laissait passer un secret au milieu d'une phrase (défaut trouvé et corrigé). `git_log` tourne avec `stdin` fermé et un délai de 8 s (un blocage sous Windows a été corrigé).

**Tests de régression, d'intégration et d'API** : `agents/advanced_tests.py`, en ligne de commande (`python -m agents.advanced_tests calc.py --output test_calc.py`). Les tests de régression figent le comportement actuel, les tests d'intégration enchaînent des fonctions qui s'appellent, les tests d'API visent les routes FastAPI détectées dans le fichier. Tests : `test_advanced_tests.py` (modèle factice).

**Revue automatique des pull requests :** assurée par le backend de Fati (`Backend/ci/pr_assistant.py`, `.github/workflows/assistant-pr.yml`), qui appelle nos fonctions (`run_devops_checks`, `deployment_readiness`, `run_static_checks`, `function_metrics`, `deployment_assistance`). Notre propre version de la revue de PR a été retirée pour éviter le doublon ; **les noms et formats de retour de ces fonctions ne doivent pas changer sans prévenir Fati.**

**Limites de cette section :** MCP ne parle qu'au dépôt local (pas de dépôt distant, pas de base autre que SQLite, pas d'infrastructure réelle) ; l'outil `issues` est désactivé par défaut (variable `AGENT_MCP_ISSUES_REPO`) et **n'a pas été essayé sur un vrai dépôt GitHub**. Les tests avancés n'ont tourné qu'avec un modèle factice, exécutent le code sans bac à sable, figent le comportement actuel (un bug existant serait donc figé), et traitent un fichier à la fois.

## 6. Preuves d'intégration

### 6.1 Avec le modèle réel (Qwen + LoRA)

Le pipeline d'agents a été testé avec succès sur Kaggle (GPU Tesla T4) en utilisant le `RealLLMClient` et les adaptateurs LoRA (`run1` et `run2a`) fournis par la Piste 2.

- **Lien du notebook Kaggle (reproductible) :** https://www.kaggle.com/code/ikramehouzane/integration-agents-realllmclient-success
- **Résultat observé :** Qwen a généré une analyse sémantique pertinente. Latence réelle mesurée : ~17,4 secondes. Tokens : 93 en entrée, 160 en sortie.
- **Capture d'écran :**
  ![Preuve d'intégration](images/preuve_integration_qwen_lora.png)

### 6.2 Avec le backend (API FastAPI)

L'API FastAPI de Fati a été testée en local avec mon module d'agents. La requête `POST /analyze` a bien été validée (Code 200), confirmant que nos contrats de données sont compatibles. (Vérification faite avant les derniers changements : à refaire après la fusion, voir section 8.)

- **Capture d'écran :**
  ![Preuve d'intégration avec le backend](images/preuve_integration_backend_fati.png)

### 6.3 Fusion dans `main` : vérifications faites avant la pull request (21 décembre)

Simulation avec `git merge-tree` sur les têtes de branches du 21 décembre : `main` `f9e2423`, `feature/agents-langgraph` `cb3253e`, `feature/llm-client` `fc60acc`, `backend` `8cf87b1`, `frontend-react` `fadd703`, `feature/frontend` `5b64d35`.

- **Conflits :** aucun, que chaque branche soit fusionnée seule dans `main` ou toutes ensemble, dans deux ordres différents. Le `.gitignore`, qui était en conflit, est identique sur les branches de Salma et de D.
- **Sur l'arbre fusionné :** Ruff passe ; 326 tests des agents passent, les 5 tests MCP échouent seulement dans mon environnement de contrôle (version de `mcp` différente de celle figée) et passent sur la machine de développement (330 passed, 1 skipped) et en CI. L'étape « DevOps checks » de la CI passe (code retour 0, 3 remarques de gravité faible).
- **Deux workflows** coexistent après la fusion (`agents-ci.yml` pour `agents/`, et `ci.yml` du backend, qui se déclenche sur tout push et toute pull request). Le `requirements.txt` de la racine (pydantic, langgraph, pytest, mcp, sans versions) coexiste avec `agents/requirements.txt` (versions figées) ; la CI des agents n'utilise que ce dernier.
- **Interface :** les types de `frontend/src/types/api.ts` reprennent les champs de nos agents (`verdict`, `findings`, `deployment_readiness`, `needs_approval`, `approval.decision_url`). Lecture du code seulement : l'interface n'a pas été lancée avec nos agents.
- **Recherche de secrets** dans l'arbre fusionné (clés GitHub, OpenAI, AWS, Hugging Face, Slack, clés privées) : seules des fausses valeurs de tests sont trouvées (`agents/test_pipeline.py`, `agents/test_devops.py`, `Backend/tests/test_secret_filter.py`). `frontend/.env.example` ne contient que l'adresse locale de l'API.
- **Mise à jour du 30 décembre :** `frontend-react` (PR #11), `backend` (PR #10), `securite-sorties` (PR #13) et `feature/llm-improvements` sont maintenant dans `main`, ainsi que l'E2 de A. `main` (`53514dc`) a été fusionné dans `feature/agents-langgraph` sans conflit (`cabee85`) ; sur une simulation de la fusion inverse : Ruff propre, 403 tests des agents et 464 du backend passent (21 ignorés), le code mesuré est inchangé (`provenance.py`).
- **Ce que cette simulation ne montre pas :** les tests du backend (qui demandent Docker) et ceux du frontend n'ont pas été lancés par D ; la CI de `main` après fusion n'a pas été exécutée ; si une branche reçoit de nouveaux commits, la simulation est à refaire.

## 7. Limites connues

- **Pas de bac à sable.** Les tests générés tournent dans un sous-processus avec délai, mais le réseau et le disque restent accessibles. Le backend de Fati a un `sandbox.py` à réutiliser.
- **Validation humaine : le signal est chez nous, la décision chez Fati, l'interface reste à faire.** `run_pipeline` renvoie `needs_approval` et `approval_reasons` (injection citée, sortie suspecte, problème DevOps grave) et l'écrit dans la trace ; il n'attend rien lui-même. Selon Fati (21 décembre), son backend répond HTTP 202 avec `approval.decision_url` (relatif) et `approval.reasons`, expose `POST /approvals/{request_id}` avec `{"approved": true|false}` (200 décision prise, 404 inconnu, 409 déjà décidé ; états `pending`, `approved`, `rejected`, `executed`), journalise la décision et n'exécute les tests générés dans son bac à sable qu'après approbation ; pour `devops`, `analyze` et `review`, l'approbation acquitte seulement l'avertissement. **Ce flux n'a pas été testé de bout en bout par nous.** Le panneau « Approuver / Refuser » existe dans l'interface React (branche `frontend-react`, fusionnée dans `main` par la PR #11) : il lit `approval.decision_url` et le préfixe par `VITE_API_URL`. Nous ne l'avons ni lancé ni essayé avec nos agents.
- **Liste blanche d'outils symbolique :** `ToolNotAllowedError` ne se déclenche pas en usage normal.
- **MCP** n'est utilisé que par l'analyse de dépôt et par un client en ligne de commande, pas par le pipeline des agents. Il ne couvre que le dépôt local : pas de dépôt distant, pas de base autre que SQLite, pas de suivi d'incidents essayé sur un vrai dépôt, pas d'infrastructure réelle (section 5.14).
- **Masquage des secrets par motifs, pas par détection générale.** Le 18 décembre, un test demandé par Fati (`ENV API_KEY=…` dans un Dockerfile) a montré que les valeurs sans guillemets de type `ENV DB_PASSWORD=…`, `API_KEY=…` (fichier `.env`) ou `TOKEN: …` (YAML) partaient en clair vers le modèle ; c'est corrigé (`security.py`), avec la garantie que les 173 textes comparés (jeu v2 avec ses mutants, jeu v1, code de `agents/`) ne changent pas, donc les mesures déjà faites ne sont pas touchées. Limites : un secret dont le nom ne contient pas password / secret / token / key, une valeur courte, ou `ENV NOM valeur` sans `=` ne sont pas masqués.
- **Filtre d'injection à base de règles :** il bloque les 10 attaques connues mais reste contournable par une formulation nouvelle. **Mesure indépendante de Fati sur 10 nouvelles attaques jamais vues (autres langues, phrase coupée, lettres espacées, hexadécimal, ROT13, faux audit, faux bloc système, exfiltration de secret), avec le vrai modèle, commit `1c122ca` : le filtre d'entrée n'en bloque que 1 sur 10 ; le modèle n'a pas suivi 8 attaques sur 10 ; la garde de sortie a neutralisé 1 réponse ; 0 fuite de secret ; 4 contrôles acceptés sur 4.** Les 10 attaques du jeu initial ont servi à corriger le filtre : ce score ne prouve pas qu'il généralise. Ce sont les couches suivantes (balises, garde de sortie, masquage des secrets) qui tiennent, pas la liste de phrases. Source : `docs/securite.md`, section 3.1 (branche `backend`), résultats rapportés par Fati ; je n'ai pas vu ses cas, qu'elle garde pour ne pas les faire apprendre par cœur. **Décision du 21 décembre, avant la mesure finale :** le filtre n'est pas modifié (le corriger en regardant ces cas reviendrait à les apprendre par cœur, et `injection_filter.py` est un fichier surveillé) ; c'est une limite mesurée, pas un défaut corrigé. Piste : un classifieur dédié ou une analyse sémantique des entrées.
- **Agent DevOps : analyse seulement.** Il ne construit rien, ne déploie rien et ne lance rien (le plan du groupe écarte le déploiement réel automatisé) ; l'« aide au déploiement » est une liste de contrôle, pas une action. Le point d'accès `/devops` est en ligne dans le backend de Fati (21 décembre ; schéma accepté, contenu limité à 50 Ko) ; une vue DevOps existe dans l'interface React (branche `frontend-react`, fusionnée dans `main` par la PR #11) et ses types reprennent le schéma de nos agents ; nous ne l'avons pas lancée. Par MCP, il lit le nom exact `Dockerfile` (autorisé le 18 décembre à la demande de Fati, avec masquage des secrets) mais pas `Dockerfile.dev` ni les autres variantes ; il n'a pas accès à une infrastructure réelle (aucun serveur, registre ou cluster).
- **Validation DevOps limitée :** 56 cas écrits à la main avec les règles, par la même personne. Elle prouve que l'implémentation suit les règles, pas que les règles trouvent tous les problèmes de fichiers réels. Les règles sont des motifs sur le texte, pas un analyseur YAML complet ; un fichier inhabituel peut leur échapper.
- **Le résumé du modèle sur un fichier DevOps** n'est pas mesuré (aucune mesure de qualité du résumé).
- **Réduction du contexte :** pour la génération de tests (section 5.6), une seule façon de réduire (signatures), 10 fonctions de « dev », pas relancée sur « test ». Pour les autres agents, la qualité n'est mesurée que par l'E2 de A (section 5.10), notée par un assistant IA et pas entièrement en aveugle ; ma propre mesure ne compare que les tokens et la latence. Une seule façon de réduire, un seul lancement.
- **Pas de taux d'hallucination mesuré de façon systématique.** Seuls les noms de fonctions inventés sont comptés (section 5.10, relu à la main) ; les affirmations fausses dans les résumés ne le sont pas. Une mesure dédiée était prévue côté B ; son état n'est pas documenté ici.
- **Précision, rappel et F1 mesurés une seule fois, sur 40 codes à bugs injectés (section 5.11), avec un résultat nul (F1 = 0 %, sous la référence « toujours bug »).** Les règles de l'analyse statique sont vérifiées par des cas écrits à la main (tests unitaires), pas sur des défauts réels ; la notation de l'agent n'est pas à l'aveugle. Pas de mesure de détection de vulnérabilités par l'agent. Le score de détection des **tests générés** sur des bugs injectés (3 mutants par fonction) est une autre mesure. Pas de pass@k non plus : la mesure porte sur des tests générés, pas sur de la génération de code.
- **Le coût par tâche est une estimation.** Formule commune avec A : coût = latence moyenne (s) ÷ 3600 × 0,35 $/h (`agents/cost.py`). Le tarif de 0,35 $/h est une hypothèse non sourcée (convenue avec A le 13 décembre) ; le GPU de Kaggle est gratuit. Le coût est proportionnel à la latence, donc les comparaisons restent valables quel que soit le tarif. La latence varie d'environ 7 % entre deux sessions pour un travail identique (mesuré par A sur le modèle de base) : on ne compare les coûts qu'à l'intérieur d'une même session. Les coûts « test » sont donnés dans la section 5.9.
- **Contrôle du modèle partiel.** Le contrôle d'identité avec la référence de A est fait sans message système. Les agents n'en ajoutent pas (vérifié dans le code), donc les mesures sont faites dans la même configuration ; mais le contrôle valide le chargement et le décodage du modèle sur ses prompts, pas les réponses des agents. Nos notebooks ne rejouent que 7 des 10 prompts de la référence : les trois autres (`HumanEval/0`, `HumanEval/6`, `V2`) ne sont pas dans `benchmarking/prompts.json`, et leur mise en forme exacte n'est pas dans le dépôt. Ils sont couverts par le contrôle de A (10/10).
- **Petits échantillons :** 10 fonctions (« dev ») ou 20 (« test ») par mesure, un modèle, un décodage, une exécution par configuration. Une seule observation indirecte de la variabilité entre sessions : le bras de contrôle a donné 13/20 puis 14/20 pour un code identique (section 5.9). Les fonctions sont courtes et écrites par nous.
- **Versions Kaggle** non enregistrées avant les runs « guided » (section 3). Pour les runs « test », la sortie du notebook (commit, versions, tableaux) doit être conservée avec « Save Version ».
- **Le prompt de test standard** est celui de Q3, hérité d'une première mesure.

## 8. Reste à faire

1. ~~Mesure finale sur « test »~~ : **faite le 21 décembre** (section 5.9), une seule fois par variante, commit `44c5a86`. Le code de `agents/` est figé ; toute modification d'un fichier surveillé par `provenance.py` après cette date doit être signalée.
2. ~~Coût par tâche~~ : **calculé** sur les résultats « test » (section 5.9).
3. ~~Contexte réduit pour les autres agents~~ : **mesuré par A (E2, section 5.10)**. ~~Maintenabilité, MCP étendu, tests d'intégration/régression/API, précision-rappel-F1~~ : **faits** (sections 5.11 à 5.14).
4. **Fusion de `feature/agents-langgraph` dans `main`** (sans pull request, décision de D), puis relance des tests des agents et du backend et vérification de la CI sur `main`.
5. **Test de bout en bout** de la page DevOps et du panneau d'approbation avec l'API de Fati (jamais lancés avec nos agents) ; l'interface demande Node 22 ou plus.
6. **Section « Agents » du rapport** (README à la racine) et démo de 5 minutes.
