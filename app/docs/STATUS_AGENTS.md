# État d'avancement : Piste 4 (Agents)

**Auteur :** Ikrame Houzane (D)
**Date :** 12 décembre 2026
**Branche :** `feature/agents-langgraph`
**Statut :** agents, expériences Q3, Q4, jeu v2 (partie « dev ») et ablation du contexte terminés ; mesure finale sur « test » et fusion dans `main` à faire ; limites connues en section 7.

## 1. Résumé

| Question | Réponse mesurée | Niveau de preuve |
|---|---|---|
| Un ou plusieurs agents pour générer des tests ? | Pas de gain de qualité démontré. Multi-agent : environ 2 fois plus d'appels, de tokens et de temps. | 2 jeux de 10 fonctions, un seul modèle, test des signes p = 1,0 sur v2 « dev » |
| Une boucle de correction améliore-t-elle les tests ? | Oui sur v1 (6 → 8 valides sur 10) ; sur v2 elle sauve surtout les réponses illisibles. Quand elle corrige, elle supprime souvent l'assertion fautive au lieu de corriger la valeur. | 10 fonctions, non significatif |
| Un prompt « optimisé » aide-t-il ? | Non : deux variantes testées sur « dev », toutes deux moins bonnes que le prompt standard (essais négatifs, section 5.4). | 10 fonctions, non significatif |
| Réduire le contexte montré au modèle économise-t-il sans perdre en qualité ? | Non : environ −30 % de tokens d'entrée (−14 % à −23 % au total) mais le score de détection baisse dans les deux modes (0,30 → 0,10 en single, 0,37 → 0,20 en multi). Contexte complet conservé (section 5.6). | 10 fonctions « dev », génération seule, non démontré (p ≥ 0,125) |
| La génération apporte-t-elle quelque chose par rapport au squelette seul + correction ? | Peut-être (+0,07 à +0,17 de score de détection pour 4 à 6 fois plus de temps). À confirmer sur « test ». | 10 fonctions, non démontré |

La mesure finale sur les 20 fonctions « test » n'a **pas encore été lancée** (protocole en section 4). Aucun chiffre de ce document ne vient d'elle.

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

**Tests :** 166 passent, 1 est ignoré (liens symboliques sous Windows), Ruff sans erreur (machine de développement, 12 décembre).

**Versions figées (`agents/requirements.txt`) :** `langgraph==0.2.76`, `mcp==1.30.0`, `pydantic==2.14.4`, `pytest==9.2.0` ; `ruff==0.17.6` dans le workflow.

**Modèle pour toutes les mesures :** Qwen2.5-Coder-1.5B-Instruct + Run 1 de A (SHA-256 `02ec1511…`), bf16, adaptateur fusionné, décodage glouton, 512 tokens maximum, Kaggle Tesla T4, via le backend `qwen_run1.py` de B (commit `a6e3907`). Avant chaque mesure, le modèle doit redonner les réponses de référence de A (contrôle de A sur les 10 prompts du protocole : 10/10 réponses identiques à la référence, et 15/15 sur P1 à P15, sans message système ; notre contrôle dans les notebooks porte sur les 7 prompts de la référence présents dans `benchmarking/prompts.json` (P1, P2, P7, P9, P10, P13, P14) : 7/7). **A a confirmé le 15 décembre que le Run 1 (SHA-256 `02ec1511…`) est l'adaptateur final** : aucun autre entraînement n'est prévu, les runs 2A et 3 sont refusés. Attention : le backend `qwen_lora` charge le modèle en 4 bits (NF4) même avec `precision="fp16"` ; les anciennes mesures Q3 faites ainsi sont abandonnées.

**Environnement Kaggle :** les runs « guided » et « guided2 » ont tourné avec `langgraph 1.2.17`, `langchain-core 1.7.0`, `pydantic 2.14.1`, `pytest 8.4.2`, `mcp 1.30.0`, `peft 0.21.2`, `torch 2.11.0+cu130`, `transformers 5.20.2`. Les versions Kaggle des runs précédents n'ont **pas été enregistrées** (image Kaggle par défaut). Les tests locaux et la CI utilisent `langgraph 0.2.76`.

**Notebooks Kaggle** (un notebook par expérience, « Save Version » fait au moment de la mesure) :

| Expérience | Notebook | Commit | Lien |
|---|---|---|---|
| Q3 (v1) | `Q3_Final_Experiment_Run1` | `2af0e98` | https://www.kaggle.com/code/ikramehouzane/q3-final-experiment-run1 |
| Q4 | `Q4_Repair_Run1` | `5eec034` | https://www.kaggle.com/code/ikramehouzane/q4-repair-run1 |
| v2 « dev », prompt standard | `Q3v2_dev_Run1` | `a1530b4` | https://www.kaggle.com/code/ikramehouzane/q3v2-dev-run1 |
| v2 « dev », prompt guided | `Q3v2_dev_guided_Run1_7e5e…` (Save & Run All) | `7e5e50f` | https://www.kaggle.com/code/ikramehouzane/q3v2-dev-guided-run1?scriptVersionId=381694524 |
| v2 « dev », prompt guided2 | `Q3v2_dev_guided2_Run1` (Quick Version) | `721fad8`, reproduit sur `7893a84` | https://www.kaggle.com/code/ikramehouzane/q3v2-dev-guided-run1?scriptVersionId=381830278 |
| v2 « dev », ablation du contexte (full, reduced, reduced_doc) | `Q3v2_dev_ablation_Run1` | `6c99ab5` | [Notebook Kaggle](https://www.kaggle.com/code/ikramehouzane/q3v2-dev-ablation-contexte-run1) |

**Les runs « guided » et « guided2 » sont deux versions du même notebook Kaggle** (`q3v2-dev-guided-run1`). Le lien court ouvre toujours la dernière version (guided2) : utiliser les liens avec `scriptVersionId`, un par version.
- « guided » : version `Q3v2_dev_guided_Run1_7e5e…`, *Save & Run All*, 15 min 59 s, commit `7e5e50f`.
- « guided2 » : version `Q3v2_dev_guided2_Run1`, *Quick Version* de l'exécution interactive (les 10 s affichées sont la durée de la sauvegarde, pas celle du calcul). Le notebook a cloné `7893a84`, dont le code `agents/`, `llm/` et `models/` est identique à `721fad8` (seuls changent `PREREGISTRATION_AGENTS_V2.md` et `v2_dev_guided2.json`). Les scores et les tokens sont **identiques** à ceux du premier run sur `721fad8` ; seule la latence varie de moins d'une seconde.
- Une version annulée (`…guided2_Run1_721f…`, « Cancelled after 0 seconds ») figure dans l'historique : elle est vide, à ignorer.

## 4. Protocole

- **v1** (`PROBLEMS` dans `evaluate_quality.py`) : 10 fonctions d'une ligne, un bug chacune. Gardé tel quel : c'est le premier essai.
- **v2** (`eval_set_v2.py`) : 30 fonctions réalistes (branches, exceptions, chaînes, listes, dictionnaires, deux classes) avec docstring, et **3 versions buggées chacune** (90 bugs). Des tests écrits à la main prouvent que chaque bug est détectable. Le jeu est séparé en **« dev »** (10 fonctions, pour régler) et **« test »** (20 fonctions, à lancer **une seule fois**, le script refuse de relancer).
- **Mesure :** un test est jugé sur le **score de détection** (part des 3 bugs détectés, 0 s'il échoue sur le code correct). Le nombre de tests qui passent seul ne mesure pas la qualité : un test avec une seule assertion passe mais détecte peu. Intervalles de confiance à 95 % (Wilson) et test des signes pour comparer deux modes.
- **Pré-enregistrement :** [PREREGISTRATION_AGENTS_V2.md](PREREGISTRATION_AGENTS_V2.md), écrit avant le run « guided », avec deux amendements datés écrits après avoir vu les résultats (l'historique Git en fait foi).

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

**Lien avec le travail de A.** A a pré-enregistré cette expérience (E2 dans `TOKEN_OPT_PREREGISTRATION.md`) mais ne l'a pas réalisée ; son E1 porte sur l'optimisation du prompt côté sortie, pour d'autres tâches. Cette ablation est donc la seule mesure de la réduction de contexte du rapport. Elle doit être citée comme telle, et E2 comme « pré-enregistrée par A, non réalisée ».

### 5.7 Ce qu'on peut écrire dans le rapport, et ce qu'il faut éviter

- **À écrire :** « Sur nos jeux de 10 fonctions, nous n'observons pas de gain de qualité démontré du multi-agent, pour un coût environ double. »
- **À écrire :** « La boucle de correction sauve des tests illisibles ou faux, mais elle supprime souvent l'assertion fautive plutôt que de corriger la valeur attendue. »
- **À écrire :** « Sur 10 fonctions, réduire le contexte aux signatures a économisé environ 30 % des tokens d'entrée (14 à 23 % au total) mais a fait baisser le score de détection dans les deux modes ; la différence n'est pas démontrée (p ≥ 0,125). Nous gardons le contexte complet. »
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

## 7. Limites connues

- **Pas de bac à sable.** Les tests générés tournent dans un sous-processus avec délai, mais le réseau et le disque restent accessibles. Le backend de Fati a un `sandbox.py` à réutiliser.
- **Validation humaine : seulement le signal.** `run_pipeline` renvoie `needs_approval` et `approval_reasons` (injection citée, sortie suspecte, problème DevOps grave) et l'écrit dans la trace. Rien ne s'arrête pour attendre une décision : l'arrêt, le bouton « Approuver / Refuser » et le journal de la décision restent à faire côté API (Fati) et interface (Mina). L'exécution des tests générés est décidée par l'appelant, qui fournit l'exécuteur.
- **Liste blanche d'outils symbolique :** `ToolNotAllowedError` ne se déclenche pas en usage normal.
- **MCP** n'est utilisé que par l'analyse de dépôt, pas par le pipeline des agents.
- **Masquage des secrets par motifs, pas par détection générale.** Le 18 décembre, un test demandé par Fati (`ENV API_KEY=…` dans un Dockerfile) a montré que les valeurs sans guillemets de type `ENV DB_PASSWORD=…`, `API_KEY=…` (fichier `.env`) ou `TOKEN: …` (YAML) partaient en clair vers le modèle ; c'est corrigé (`security.py`), avec la garantie que les 173 textes comparés (jeu v2 avec ses mutants, jeu v1, code de `agents/`) ne changent pas, donc les mesures déjà faites ne sont pas touchées. Limites : un secret dont le nom ne contient pas password / secret / token / key, une valeur courte, ou `ENV NOM valeur` sans `=` ne sont pas masqués.
- **Filtre d'injection à base de règles :** il bloque les 10 attaques connues mais reste contournable par une formulation nouvelle. **Mesure indépendante de Fati sur 10 nouvelles attaques jamais vues (autres langues, phrase coupée, lettres espacées, hexadécimal, ROT13, faux audit, faux bloc système, exfiltration de secret), avec le vrai modèle, commit `1c122ca` : le filtre d'entrée n'en bloque que 1 sur 10 ; le modèle n'a pas suivi 8 attaques sur 10 ; la garde de sortie a neutralisé 1 réponse ; 0 fuite de secret ; 4 contrôles acceptés sur 4.** Les 10 attaques du jeu initial ont servi à corriger le filtre : ce score ne prouve pas qu'il généralise. Ce sont les couches suivantes (balises, garde de sortie, masquage des secrets) qui tiennent, pas la liste de phrases. Source : `docs/securite.md`, section 3.1 (branche `backend`), résultats rapportés par Fati ; je n'ai pas vu ses cas, qu'elle garde pour ne pas les faire apprendre par cœur.
- **Agent DevOps : analyse seulement.** Il ne construit rien, ne déploie rien et ne lance rien (le plan du groupe écarte le déploiement réel automatisé) ; l'« aide au déploiement » est une liste de contrôle, pas une action. Il n'a pas de point d'accès dans l'API de Fati ni d'affichage dans l'interface. Par MCP, il lit le nom exact `Dockerfile` (autorisé le 18 décembre à la demande de Fati, avec masquage des secrets) mais pas `Dockerfile.dev` ni les autres variantes ; il n'a pas accès à une infrastructure réelle (aucun serveur, registre ou cluster).
- **Validation DevOps limitée :** 56 cas écrits à la main avec les règles, par la même personne. Elle prouve que l'implémentation suit les règles, pas que les règles trouvent tous les problèmes de fichiers réels. Les règles sont des motifs sur le texte, pas un analyseur YAML complet ; un fichier inhabituel peut leur échapper.
- **Le résumé du modèle sur un fichier DevOps** n'est pas mesuré (aucune mesure de qualité du résumé).
- **Ablation du contexte limitée à la génération de tests** (section 5.6) : une seule façon de réduire (signatures), 10 fonctions de « dev », pas relancée sur « test ». Les contextes réduits des agents d'analyse, de documentation et de revue ne sont pas mesurés.
- **Pas de taux d'hallucination.**
- **Le coût par tâche est une estimation.** Formule commune avec A : coût = latence moyenne (s) ÷ 3600 × 0,35 $/h (`agents/cost.py`). Le tarif de 0,35 $/h est une hypothèse non sourcée (convenue avec A le 13 décembre) ; le GPU de Kaggle est gratuit. Le coût est proportionnel à la latence, donc les comparaisons restent valables quel que soit le tarif. La latence varie d'environ 7 % entre deux sessions pour un travail identique (mesuré par A sur le modèle de base) : on ne compare les coûts qu'à l'intérieur d'une même session. Les coûts ne sont pas encore calculés sur des résultats « test ».
- **Contrôle du modèle partiel.** Le contrôle d'identité avec la référence de A est fait sans message système. Les agents n'en ajoutent pas (vérifié dans le code), donc les mesures sont faites dans la même configuration ; mais le contrôle valide le chargement et le décodage du modèle sur ses prompts, pas les réponses des agents. Nos notebooks ne rejouent que 7 des 10 prompts de la référence : les trois autres (`HumanEval/0`, `HumanEval/6`, `V2`) ne sont pas dans `benchmarking/prompts.json`, et leur mise en forme exacte n'est pas dans le dépôt. Ils sont couverts par le contrôle de A (10/10).
- **Petits échantillons :** 10 fonctions par mesure, un modèle, un décodage, une exécution par configuration. Aucune variabilité mesurée. Les fonctions sont courtes et écrites par nous.
- **Versions Kaggle** non enregistrées avant les runs « guided » (section 3).
- **Le prompt de test standard** est celui de Q3, hérité d'une première mesure.

## 8. Reste à faire

1. **Mesure finale sur « test »** (20 fonctions), **une seule fois** : « standard », « guided2 » et le bras « squelette + correction », une fois le code et les prompts figés (avant le gel du 28 décembre).
2. **Coût par tâche** : formule branchée (`agents/cost.py`, tarif convenu avec A) ; à calculer sur les résultats « test ».
3. **Décisions de groupe :** arrêt et bouton de validation humaine (Fati, Mina), bac à sable de Fati, point d'accès `devops` dans l'API de Fati.
4. **Pull request vers `main`** (le point du 15 décembre) et test de bout en bout avec l'API de Fati et l'interface de A.
5. **Section « Agents » du rapport** et démo de 5 minutes.
