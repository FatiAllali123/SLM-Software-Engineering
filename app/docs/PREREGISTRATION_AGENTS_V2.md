# Pré-enregistrement : prompt de tests « standard » contre « guided » (agents, jeu v2)

Ce document est committé **avant** de lancer la variante « guided ». Il fixe la question, la règle de décision et les limites,
pour que les résultats ne soient pas interprétés après coup.

## Contexte

- Premier essai (v1, 10 fonctions d'une ligne) : single et multi-agent à égalité, 6/10 tests valides chacun, corrigeables en partie
  par une boucle de débogage (6 → 8) qui consiste surtout à supprimer l'assertion fautive.
- Mesure sur le jeu v2, partie « dev » (10 fonctions, 30 bugs), prompt « standard », commit `a1530b4`, empreinte des prompts `e2b99169406f` :
  score de détection moyen 0,30 (single) et 0,37 (multi) ; test des signes single contre multi : p = 1,0 (différence non démontrée).
- Causes d'échec observées sur « dev » : valeurs attendues fausses (`FizzBuzz == '0'`, `2,33 == 2,0`) et exceptions inventées
  (`DID NOT RAISE ValueError`). Quand un test passe, il détecte peu de bugs (surtout les cas limites).

## Question

Un prompt optimisé (« guided ») améliore-t-il la qualité des tests par rapport au prompt « standard » ? C'est l'ablation « prompt standard
contre prompt optimisé » demandée par le sujet.

## Les deux variantes

- **standard** : prompt de Q3/Q4, inchangé (squelette pytest à compléter).
- **guided** : pas de squelette ; six règles explicites (tester chaque comportement de la docstring, cas limites, exception testée
  **seulement** si elle est levée dans le code, entrées petites et calcul pas à pas, pas de réécriture de la fonction, un seul bloc de code)
  et des **faits calculés par analyse statique** (exceptions levées, nombre de conditions et de boucles par fonction), jamais par le modèle.

Ce qui ne change pas : modèle (Run 1, bf16), décodage (température 0), analyse transmise en multi-agent, boucle de débogage (prompt et 2 tours),
jeu de fonctions, bugs, juge. Une seule chose varie : le prompt de génération de tests.

## Hypothèses (écrites avant la mesure)

- H1 : « guided » réduit les exceptions inventées (règle 3 + faits).
- H2 : « guided » augmente le score de détection moyen (règles 1 et 2), sans baisser le nombre de tests qui passent sur le code correct.
- On ne fait **aucune** hypothèse sur single contre multi.

## Mesures

Pour chaque mode : nombre de tests qui passent sur le code correct, score de détection moyen (part des 3 bugs détectés, 0 si le test échoue
sur le code correct), nombre de fonctions où les 3 bugs sont détectés, appels, tokens, latence. Comparaison par paires et test des signes
(`python -m agents.compare_runs`). Les intervalles de confiance sont à 95 % (Wilson).

## Règle de décision (fixée maintenant)

1. On lance « guided » sur **dev**. On compare à « standard » sur dev.
2. « guided » est retenu comme prompt par défaut du produit si, dans **les deux modes**, son score de détection moyen est **supérieur** à celui
   de « standard » **et** que le nombre de tests passant sur le code correct n'est pas inférieur. Sinon, « standard » reste le défaut
   et « guided » est rapporté comme essai négatif.
3. Avec 10 fonctions, ce critère est pratique, **pas statistique** : une différence peut être réelle sans être démontrée. On l'écrit ainsi.
4. **Au plus une révision** du prompt « guided », committée avec la raison, si un défaut évident apparaît (par exemple sortie illisible).
   Toute autre modification d'un prompt après avoir vu un résultat est interdite.
5. Une fois le code et les prompts figés (avant le gel du code du 28 décembre), on lance **les deux variantes une seule fois sur « test »**
   (20 fonctions, jamais utilisées pour régler). Ce résultat est celui du rapport, quelle que soit la variante retenue.

## Limites à citer dans le rapport

- Un seul modèle de 1,5 milliard de paramètres, un seul décodage, un seul tirage : pas de mesure de variabilité.
- 10 fonctions pour le réglage et 20 pour le test : des écarts de 1 ou 2 fonctions ne sont pas significatifs.
- Les fonctions sont courtes et écrites par nous (docstrings claires) : le résultat ne dit pas comment le système se comporte sur du code réel.
- Les faits statiques ne couvrent que les `raise` explicites, pas les exceptions levées par des appels internes.
- Le coût est une estimation (formule du notebook d'analyse de Mina : latence ÷ 3600 × tarif horaire du GPU).

---

## Amendement 1 (12 décembre, écrit APRÈS avoir vu le premier run « guided »)

Cet amendement est ajouté après la lecture des résultats. Il est committé tel quel : l'historique Git en fait foi.

### Résultat du premier run « guided » (commit `7e5e50f`, empreinte des prompts `53eb3d5f5e76`, jeu « dev »)

| | Passent sur le code correct | Score de détection moyen |
|---|---|---|
| single, standard → guided | 6 → 3 sur 10 | 0,30 → 0,20 |
| multi, standard → guided | 7 → 3 sur 10 | 0,37 → 0,13 |

Test des signes : p = 0,69 (single) et p = 0,22 (multi), différence non démontrée. Après la boucle de correction : single 0,30 → 0,43,
multi 0,40 → 0,43 (p = 0,45 et 1,0), non démontré non plus.

### Ce que l'on a constaté

- **Défaut évident (règle 4) :** 6 réponses « guided » sur 20 étaient coupées à la limite de 512 tokens (bloc de code jamais fermé), contre 1 sur 20
  avec « standard ». Le modèle recopie la fonction puis répète les mêmes tests. La réponse est alors illisible, le pipeline garde le squelette
  (`assert result is not None` avec des 0), qui échoue sur le code correct. Une grande partie de la baisse vient de là, pas des règles elles-mêmes.
- **H1 (moins d'exceptions inventées) :** 2 cas avec « standard », 1 avec « guided ». Trop peu pour conclure.
- **La boucle de correction réussit surtout quand elle part du squelette** : elle réécrit alors les tests à partir du code et de l'erreur
  (par exemple 1 → 3 assertions et 3 bugs sur 3 détectés pour `compter_occurrences`), au lieu de supprimer une assertion.
  Les gains « après correction » de « guided » viennent de ces sauvetages, pas du prompt de génération.

### Ambiguïté de la règle de décision (signalée honnêtement)

La règle 2 ne précisait pas quelle étape compare les prompts : la génération seule ou la génération suivie de la correction. Deux lectures donnent
deux verdicts : sur la génération seule, « guided » est moins bon dans les deux modes ; après correction, il dépasse « standard » de justesse
(0,43 contre 0,30 et 0,40) sans baisse des tests passants. On retient la **génération seule** : les hypothèses H1 et H2 portent sur le prompt de
génération, et la correction est la même pour les deux variantes. **Verdict : « guided » n'est pas retenu ; « standard » reste le prompt par défaut.**
Cette lecture a été choisie après avoir vu les chiffres. Le rapport doit citer les deux lectures.

### Révision unique autorisée par la règle 4 : « guided2 »

Seule modification : les règles 5 et 6 (ne pas recopier le code de la fonction ; au plus 8 assertions au total, sans répétition ; un seul bloc).
Les règles 1 à 4 et les faits statiques sont identiques. « guided » reste inchangé dans le code (empreinte vérifiée par un test), pour que son run
reste reproductible. « guided2 » est mesuré une fois sur « dev » ; **il n'y aura plus de révision** quel que soit le résultat.
Le critère de la règle 2 s'applique à « guided2 » sur la génération seule.

### Bras de contrôle ajouté : « squelette + correction »

Pour savoir si l'appel de génération apporte quelque chose, tous les runs mesurent aussi le squelette sans génération suivi de la même boucle
de correction (0 appel de génération, au plus 2 appels de débogage). Ce bras ne dépend pas de la variante de prompt. Il sera aussi mesuré
sur « test ». Il n'existe pas dans `v2_dev.json` (run « standard » du 12 décembre) ; la comparaison sur « dev » utilisera le run « guided2 ».

### Rappel de la suite

Une fois le code et les prompts figés (avant le 28 décembre) : « standard » et « guided2 » sont lancés **une seule fois chacun** sur « test ».

---

## Amendement 2 (12 décembre, après le run « guided2 » sur « dev »)

Run : commit `721fad8`, empreinte des prompts `088fe81c0181`, Run 1 en bf16 (contrôle 7/7), `langgraph 1.2.17` sur Kaggle.

### Résultat (génération seule, 10 fonctions de « dev »)

| | Passent sur le code correct | Score de détection moyen |
|---|---|---|
| single, standard → guided2 | 6 → 3 | 0,30 → 0,10 |
| multi, standard → guided2 | 7 → 2 | 0,37 → 0,03 |

Test des signes : p = 0,125 (single) et p = 0,0625 (multi). Après la boucle de correction : single 0,30 → 0,33, multi 0,40 → 0,47 (p = 1,0 dans les deux cas).

### Décision (règle 2, lecture « génération seule » de l'amendement 1)

« guided2 » ne remplit pas le critère : son score moyen est inférieur à « standard » dans les deux modes. **« standard » reste le prompt par défaut.**
La règle 4 n'autorise qu'une révision : il n'y en aura pas d'autre. « guided » et « guided2 » sont rapportés comme **essais négatifs**.

### Diagnostic

La révision n'a pas corrigé le défaut : 10 réponses sur 20 sont encore coupées à la limite de 512 tokens (6 sur 20 avec « guided », 1 sur 20 avec « standard »)
et 17 sur 20 recopient la fonction malgré la consigne de ne pas le faire. Le modèle de 1,5 milliard de paramètres ne suit pas cette consigne. Hypothèse non testée :
le squelette du prompt « standard » ancre le format de la réponse (fonctions `test_...` directement), ce que l'absence de squelette ne fait pas.

### Observation sur le bras de contrôle « squelette + correction » (sans génération)

Sur « dev » : 9 tests sur 10 passent, 1 sur 10 détecte les 3 bugs, score de détection moyen 0,23, pour 7 appels et 45,9 s au total.
À titre de comparaison (run « standard », mêmes 10 fonctions) : génération puis correction donne 0,30 en single et 0,40 en multi, pour environ 173 s et 261 s.
La génération apporterait donc de +0,07 à +0,17 de score de détection pour 4 à 6 fois plus de temps. Ce n'est **pas démontré** (10 fonctions) : à confirmer sur « test ».
Les tests de ce bras ont souvent une seule assertion : ils passent, mais détectent peu de bugs. Le nombre de tests qui passent seul ne doit donc pas servir de critère de qualité.

### Suite

Code et prompts figés (avant le 28 décembre), puis « test » une seule fois pour « standard » et « guided2 » (règle 5), avec le bras « squelette + correction ».

---

## Ablation du contexte « complet contre réduit » (12 décembre, écrite avant tout run)

Ce texte est poussé sur GitHub **avant** que l'ablation ne tourne avec le vrai modèle. Aucun résultat de cette ablation n'existe au moment de l'écrire.

### Question

Montrer au modèle moins de code, pour générer des tests, fait-il économiser des tokens sans dégrader la détection de bugs ?

### Les trois contextes

| Contexte | Ce que le modèle voit | Statut |
|---|---|---|
| `full` | le code complet de la fonction | référence, celui de toutes les mesures précédentes |
| `reduced` | les signatures seules, sans docstring (`reduce_context`, inchangé depuis le début) | comparaison principale |
| `reduced_doc` | les signatures et les docstrings, sans le corps | **exploratoire** : sert à comprendre ce qui compte, ne décide rien |

L'analyse statique voit toujours le code complet, quel que soit le contexte. Le squelette de test (noms de fonctions, nombre d'arguments) est construit
sur le code complet dans les trois cas.

### Ce qui est fixé

- **Prompts :** « standard » (empreinte `e2b99169406f`). Le contexte ne change que le code inséré dans le prompt.
- **Code des réductions :** empreinte `b1780d0570f6` (`reduce_context` et `reduce_context_doc`), vérifiée par un test. **Aucune modification après avoir vu un résultat.**
- **Modèle et décodage :** Run 1 en bf16, décodage déterministe, 512 tokens maximum (contrôle 7/7 avant le run).
- **Jeu :** « dev » (10 fonctions, 3 bugs chacune). **Pas de relance sur « test »** : ce jeu reste réservé à la mesure finale.
- **Génération seule, sans boucle de correction** : la correction voit le code complet de la fonction et masquerait l'effet du contexte.
- **Modes :** single-agent et multi-agent. En multi-agent, l'agent d'analyse et l'agent de tests voient le même contexte réduit.
- **Un seul run par contexte** (le décodage est déterministe).

### Mesures

Principale : **score de détection moyen** par fonction (part des 3 bugs détectés, 0 si le test échoue sur le code correct), comparé à `full` par paires avec le test des signes.
Secondaires : tests qui passent sur le code correct, tokens d'entrée et de sortie moyens, latence. Contrôle d'intégrité : le bras `full` doit redonner exactement les scores de
`v2_dev.json` (génération seule), sinon l'ablation n'est pas interprétée.

### Hypothèses (écrites avant le run)

- **H1 :** `reduced` baisse le score de détection moyen dans les deux modes, parce que le modèle ne voit plus ni le corps de la fonction ni la description de son comportement (les docstrings du jeu v2).
- **H2 :** `reduced` baisse les tokens d'entrée moyens dans les deux modes. La baisse est limitée par la part fixe du prompt (consignes et squelette), qui ne dépend pas du contexte.
- **H3 (exploratoire) :** `reduced_doc` retrouve une partie du score perdu par `reduced`, avec une économie de tokens intermédiaire.

### Règle de décision

`reduced` est présenté comme un **mode économique optionnel** seulement si son score de détection moyen n'est **pas inférieur** à celui de `full` dans les deux modes **et** si ses tokens d'entrée baissent.
Sinon, il est rapporté comme dégradant la qualité, et `full` reste le contexte par défaut. Le résultat de `reduced_doc` ne change pas ce défaut.
Une différence avec p > 0,05 est écrite comme « non démontrée », jamais comme une égalité.

### Ce que cette ablation ne mesure pas

- Seule la **génération de tests** est mesurée. Les contextes réduits des agents d'analyse, de documentation et de revue ne le sont pas (en multi-agent, l'analyse voit le contexte réduit, mais seul le score des tests est évalué).
- Une seule façon de réduire (signatures, avec ou sans docstring). Le résultat ne dit rien sur d'autres réductions (résumé, sélection de fonctions voisines).
- 10 fonctions courtes, un modèle, un jeu écrit par nous : les différences moyennes ne se généralisent pas sans réserve.
- Le travail de A sur la réduction de tokens porte sur d'autres tâches et d'autres mesures : ses résultats ne sont pas réutilisés ici. À confirmer avec A pour que le rapport ne présente pas deux ablations de contexte contradictoires sans explication.

---

## Amendement 3 (12 décembre, après l'ablation du contexte sur « dev »)

Run : commit `6c99ab5`, prompts « standard » (`e2b99169406f`), réductions de contexte `b1780d0570f6`, Run 1 en bf16 (contrôle 7/7), `langgraph 1.2.17` sur Kaggle,
génération seule sur les 10 fonctions de « dev ». Le bras `full` reproduit les scores de `v2_dev.json`. Aucun changement du code, des prompts ou des réductions entre le pré-enregistrement et le run.

### Résultat (score de détection moyen, génération seule)

| Contexte | single | multi | Tokens d'entrée (single / multi) |
|---|---|---|---|
| `full` | 0,30 | 0,37 | 281,4 / 679,6 |
| `reduced` | 0,10 | 0,20 | 197,0 (−30,0 %) / 482,9 (−28,9 %) |
| `reduced_doc` | 0,10 | 0,17 | 232,6 (−17,3 %) / 605,6 (−10,9 %) |

Test des signes contre `full` : p = 0,125 et 0,375 pour `reduced` (single, multi) ; p = 0,25 et 0,25 pour `reduced_doc`. Aucune différence n'est démontrée.

### Hypothèses

- **H1** (le contexte réduit baisse le score) : observée dans le sens, dans les deux modes, non démontrée (p ≥ 0,125).
- **H2** (il baisse les tokens d'entrée) : confirmée, environ −30 % pour `reduced`.
- **H3** (`reduced_doc` retrouve une partie du score perdu) : **non confirmée** (0,10 contre 0,10 en single ; 0,17 contre 0,20 en multi).

### Décision (règle pré-enregistrée)

Le score de `reduced` est inférieur à celui de `full` dans les deux modes : **`reduced` n'est pas retenu comme mode économique ; `full` reste le contexte par défaut.** Le résultat de `reduced_doc` ne change pas ce défaut.

### Réserves à citer dans le rapport

- L'économie en tokens d'entrée (−30 %) devient −14 % (single) et −23 % (multi) en comptant les tokens de sortie, qui ne baissent pas : le modèle recopie dans le test une fonction qu'il invente. La latence ne baisse pas de façon fiable.
- Seule la génération de tests est mesurée, avec une seule façon de réduire le contexte, un modèle, un décodage déterministe et 10 fonctions courtes. La différence entre contextes n'est pas démontrée.
- Cette ablation n'a **pas** été relancée sur « test » : ce jeu reste réservé à la mesure finale.
- A avait pré-enregistré une expérience analogue (E2 dans `TOKEN_OPT_PREREGISTRATION.md`) sans la réaliser. Cette ablation est la seule mesure de la réduction de contexte du rapport.

---

## Mesure finale sur « test » (12 décembre, écrite avant tout run sur « test »)

Ce texte est poussé sur GitHub avant le premier run sur « test ». Aucun résultat sur ce jeu n'existe au moment de l'écrire.

### Ce qui est lancé

Les 20 fonctions du jeu « test » (3 bugs chacune), avec la génération de tests suivie de la boucle de correction (2 tours au plus) :
1. prompt **« standard »**, modes single-agent et multi-agent, plus le bras de contrôle « squelette + correction » ;
2. prompt **« guided2 »**, mêmes modes et même bras.

Chaque variante est lancée **une seule fois**, dans son propre notebook, avec `evaluate_final(llm, variant)` : le script vérifie les empreintes des prompts
(`e2b99169406f` pour « standard », `088fe81c0181` pour « guided2 ») et du code des contextes (`b1780d0570f6`), vérifie que le jeu v2 est valide, et refuse de relancer si le fichier de résultats existe.
Modèle : Run 1 en bf16, contrôle 7/7 avant le run, via le backend `a6e3907`. Contexte : `full`.

### Questions, mesures et hypothèses (écrites avant le run)

| Question | Mesure principale | Hypothèse |
|---|---|---|
| Q1. Single-agent ou multi-agent ? | score de détection moyen, génération seule, comparaison par paires (test des signes) ; secondaire : après correction | pas de différence démontrée, comme sur « dev » (p = 1,0) ; le multi coûte environ 2 fois plus d'appels, de tokens et de temps |
| Q2. La génération apporte-t-elle quelque chose ? | score de détection après correction, génération + correction contre squelette + correction, par fonction (test des signes), pour chaque mode | génération + correction est supérieure au squelette + correction (sur « dev » : +0,07 à +0,17, non démontré) |
| Q3. « guided2 » est-il meilleur que « standard » ? | règle 2 d'origine, sur la génération seule : retenu seulement si son score est supérieur dans les deux modes et si ses tests passants ne baissent pas | « standard » reste au moins aussi bon |

Coût : latence, tokens et coût estimé par fonction (`agents/cost.py`, formule de A, tarif horaire **indicatif** à remplacer par un tarif cité dans le rapport).

### Règles

- **Tout est rapporté, quel que soit le résultat.** Une différence avec p > 0,05 est écrite « non démontrée », jamais comme une égalité.
- **Six comparaisons** (3 questions, 2 modes pour Q2 et Q3, plus Q1) : les p-valeurs ne sont pas corrigées. Un p entre 0,008 (seuil de Bonferroni pour 6 tests) et 0,05 est un indice, pas une preuve.
- **Aucun réglage sur « test ».** Si un défaut du jeu est découvert après le run, il est rapporté comme limite ; on ne retire pas de fonction pour améliorer un score.
- **Run interrompu :** un run qui s'arrête avant d'avoir écrit son fichier n'a produit aucun résultat et peut être relancé tel quel. Relancer alors que le fichier existe (`force=True`) doit être justifié dans le rapport.
- **Gel du code :** chaque fichier de résultats enregistre l'empreinte des fichiers de `agents/` qui influencent la mesure (`agents/provenance.py`, liste `FROZEN_FILES`) et le commit.
  Avant le rendu, `python -m agents.provenance app/docs/data/v2_test.json` doit afficher ✅. Sinon, le rapport indique quels fichiers ont changé depuis la mesure, ou la mesure est refaite avec une justification.

### Ce que cette mesure ne permettra pas de dire

Elle porte sur 20 fonctions courtes écrites par nous, un modèle de 1,5 milliard de paramètres, un décodage déterministe (aucune variabilité mesurée) et la génération de tests seulement.
Le bras « squelette + correction » est calculé dans chaque run ; il sert à comparer des chaînes complètes, pas à départager des prompts.

---

## Amendement 4 (13 décembre 2026, avant toute mesure sur « test ») : durcissement de sécurité

Suite au test d'injection de C (Fati), nous avons modifié le filtre d'injection, ajouté `hardening.py` (garde de sortie, neutralisation de `'''`, rappel anti-injection conditionnel) et ajouté un rappel aux prompts de revue et de documentation.

- **Aucun prompt mesuré n'a changé.** Le prompt d'analyse est volontairement inchangé : en mode multi-agent, son résumé est transmis à l'agent de tests. Les empreintes des prompts de génération de tests (`standard` `e2b99169406f`, `guided2` `088fe81c0181`) et le test qui compare les prompts de Q3 à l'expérience d'origine passent toujours.
- **Effet attendu sur les mesures : nul** pour du code ordinaire. La garde de sortie ne touche qu'un résumé réduit à moins de deux mots ou à un objet JSON ; l'écart de tokens de sortie entre multi et single dans les runs « standard » (au moins environ 36 tokens par fonction) indique que les résumés réels sont de la prose. C'est un indice indirect : les résumés d'analyse n'ont pas été conservés dans les fichiers de résultats.
- Les mesures « dev » déjà faites ont été obtenues avant ce changement ; la mesure sur « test » se fera avec le code durci. Si un résumé réel était écarté par la garde, la trace du pipeline le signale (`suspicious_output`).
# Pré-enregistrement : prompt de tests « standard » contre « guided » (agents, jeu v2)

Ce document est committé **avant** de lancer la variante « guided ». Il fixe la question, la règle de décision et les limites,
pour que les résultats ne soient pas interprétés après coup.

## Contexte

- Premier essai (v1, 10 fonctions d'une ligne) : single et multi-agent à égalité, 6/10 tests valides chacun, corrigeables en partie
  par une boucle de débogage (6 → 8) qui consiste surtout à supprimer l'assertion fautive.
- Mesure sur le jeu v2, partie « dev » (10 fonctions, 30 bugs), prompt « standard », commit `a1530b4`, empreinte des prompts `e2b99169406f` :
  score de détection moyen 0,30 (single) et 0,37 (multi) ; test des signes single contre multi : p = 1,0 (différence non démontrée).
- Causes d'échec observées sur « dev » : valeurs attendues fausses (`FizzBuzz == '0'`, `2,33 == 2,0`) et exceptions inventées
  (`DID NOT RAISE ValueError`). Quand un test passe, il détecte peu de bugs (surtout les cas limites).

## Question

Un prompt optimisé (« guided ») améliore-t-il la qualité des tests par rapport au prompt « standard » ? C'est l'ablation « prompt standard
contre prompt optimisé » demandée par le sujet.

## Les deux variantes

- **standard** : prompt de Q3/Q4, inchangé (squelette pytest à compléter).
- **guided** : pas de squelette ; six règles explicites (tester chaque comportement de la docstring, cas limites, exception testée
  **seulement** si elle est levée dans le code, entrées petites et calcul pas à pas, pas de réécriture de la fonction, un seul bloc de code)
  et des **faits calculés par analyse statique** (exceptions levées, nombre de conditions et de boucles par fonction), jamais par le modèle.

Ce qui ne change pas : modèle (Run 1, bf16), décodage (température 0), analyse transmise en multi-agent, boucle de débogage (prompt et 2 tours),
jeu de fonctions, bugs, juge. Une seule chose varie : le prompt de génération de tests.

## Hypothèses (écrites avant la mesure)

- H1 : « guided » réduit les exceptions inventées (règle 3 + faits).
- H2 : « guided » augmente le score de détection moyen (règles 1 et 2), sans baisser le nombre de tests qui passent sur le code correct.
- On ne fait **aucune** hypothèse sur single contre multi.

## Mesures

Pour chaque mode : nombre de tests qui passent sur le code correct, score de détection moyen (part des 3 bugs détectés, 0 si le test échoue
sur le code correct), nombre de fonctions où les 3 bugs sont détectés, appels, tokens, latence. Comparaison par paires et test des signes
(`python -m agents.compare_runs`). Les intervalles de confiance sont à 95 % (Wilson).

## Règle de décision (fixée maintenant)

1. On lance « guided » sur **dev**. On compare à « standard » sur dev.
2. « guided » est retenu comme prompt par défaut du produit si, dans **les deux modes**, son score de détection moyen est **supérieur** à celui
   de « standard » **et** que le nombre de tests passant sur le code correct n'est pas inférieur. Sinon, « standard » reste le défaut
   et « guided » est rapporté comme essai négatif.
3. Avec 10 fonctions, ce critère est pratique, **pas statistique** : une différence peut être réelle sans être démontrée. On l'écrit ainsi.
4. **Au plus une révision** du prompt « guided », committée avec la raison, si un défaut évident apparaît (par exemple sortie illisible).
   Toute autre modification d'un prompt après avoir vu un résultat est interdite.
5. Une fois le code et les prompts figés (avant le gel du code du 28 décembre), on lance **les deux variantes une seule fois sur « test »**
   (20 fonctions, jamais utilisées pour régler). Ce résultat est celui du rapport, quelle que soit la variante retenue.

## Limites à citer dans le rapport

- Un seul modèle de 1,5 milliard de paramètres, un seul décodage, un seul tirage : pas de mesure de variabilité.
- 10 fonctions pour le réglage et 20 pour le test : des écarts de 1 ou 2 fonctions ne sont pas significatifs.
- Les fonctions sont courtes et écrites par nous (docstrings claires) : le résultat ne dit pas comment le système se comporte sur du code réel.
- Les faits statiques ne couvrent que les `raise` explicites, pas les exceptions levées par des appels internes.
- Le coût est une estimation (formule du notebook d'analyse de Mina : latence ÷ 3600 × tarif horaire du GPU).

---

## Amendement 1 (12 décembre, écrit APRÈS avoir vu le premier run « guided »)

Cet amendement est ajouté après la lecture des résultats. Il est committé tel quel : l'historique Git en fait foi.

### Résultat du premier run « guided » (commit `7e5e50f`, empreinte des prompts `53eb3d5f5e76`, jeu « dev »)

| | Passent sur le code correct | Score de détection moyen |
|---|---|---|
| single, standard → guided | 6 → 3 sur 10 | 0,30 → 0,20 |
| multi, standard → guided | 7 → 3 sur 10 | 0,37 → 0,13 |

Test des signes : p = 0,69 (single) et p = 0,22 (multi), différence non démontrée. Après la boucle de correction : single 0,30 → 0,43,
multi 0,40 → 0,43 (p = 0,45 et 1,0), non démontré non plus.

### Ce que l'on a constaté

- **Défaut évident (règle 4) :** 6 réponses « guided » sur 20 étaient coupées à la limite de 512 tokens (bloc de code jamais fermé), contre 1 sur 20
  avec « standard ». Le modèle recopie la fonction puis répète les mêmes tests. La réponse est alors illisible, le pipeline garde le squelette
  (`assert result is not None` avec des 0), qui échoue sur le code correct. Une grande partie de la baisse vient de là, pas des règles elles-mêmes.
- **H1 (moins d'exceptions inventées) :** 2 cas avec « standard », 1 avec « guided ». Trop peu pour conclure.
- **La boucle de correction réussit surtout quand elle part du squelette** : elle réécrit alors les tests à partir du code et de l'erreur
  (par exemple 1 → 3 assertions et 3 bugs sur 3 détectés pour `compter_occurrences`), au lieu de supprimer une assertion.
  Les gains « après correction » de « guided » viennent de ces sauvetages, pas du prompt de génération.

### Ambiguïté de la règle de décision (signalée honnêtement)

La règle 2 ne précisait pas quelle étape compare les prompts : la génération seule ou la génération suivie de la correction. Deux lectures donnent
deux verdicts : sur la génération seule, « guided » est moins bon dans les deux modes ; après correction, il dépasse « standard » de justesse
(0,43 contre 0,30 et 0,40) sans baisse des tests passants. On retient la **génération seule** : les hypothèses H1 et H2 portent sur le prompt de
génération, et la correction est la même pour les deux variantes. **Verdict : « guided » n'est pas retenu ; « standard » reste le prompt par défaut.**
Cette lecture a été choisie après avoir vu les chiffres. Le rapport doit citer les deux lectures.

### Révision unique autorisée par la règle 4 : « guided2 »

Seule modification : les règles 5 et 6 (ne pas recopier le code de la fonction ; au plus 8 assertions au total, sans répétition ; un seul bloc).
Les règles 1 à 4 et les faits statiques sont identiques. « guided » reste inchangé dans le code (empreinte vérifiée par un test), pour que son run
reste reproductible. « guided2 » est mesuré une fois sur « dev » ; **il n'y aura plus de révision** quel que soit le résultat.
Le critère de la règle 2 s'applique à « guided2 » sur la génération seule.

### Bras de contrôle ajouté : « squelette + correction »

Pour savoir si l'appel de génération apporte quelque chose, tous les runs mesurent aussi le squelette sans génération suivi de la même boucle
de correction (0 appel de génération, au plus 2 appels de débogage). Ce bras ne dépend pas de la variante de prompt. Il sera aussi mesuré
sur « test ». Il n'existe pas dans `v2_dev.json` (run « standard » du 12 décembre) ; la comparaison sur « dev » utilisera le run « guided2 ».

### Rappel de la suite

Une fois le code et les prompts figés (avant le 28 décembre) : « standard » et « guided2 » sont lancés **une seule fois chacun** sur « test ».

---

## Amendement 2 (12 décembre, après le run « guided2 » sur « dev »)

Run : commit `721fad8`, empreinte des prompts `088fe81c0181`, Run 1 en bf16 (contrôle 7/7), `langgraph 1.2.17` sur Kaggle.

### Résultat (génération seule, 10 fonctions de « dev »)

| | Passent sur le code correct | Score de détection moyen |
|---|---|---|
| single, standard → guided2 | 6 → 3 | 0,30 → 0,10 |
| multi, standard → guided2 | 7 → 2 | 0,37 → 0,03 |

Test des signes : p = 0,125 (single) et p = 0,0625 (multi). Après la boucle de correction : single 0,30 → 0,33, multi 0,40 → 0,47 (p = 1,0 dans les deux cas).

### Décision (règle 2, lecture « génération seule » de l'amendement 1)

« guided2 » ne remplit pas le critère : son score moyen est inférieur à « standard » dans les deux modes. **« standard » reste le prompt par défaut.**
La règle 4 n'autorise qu'une révision : il n'y en aura pas d'autre. « guided » et « guided2 » sont rapportés comme **essais négatifs**.

### Diagnostic

La révision n'a pas corrigé le défaut : 10 réponses sur 20 sont encore coupées à la limite de 512 tokens (6 sur 20 avec « guided », 1 sur 20 avec « standard »)
et 17 sur 20 recopient la fonction malgré la consigne de ne pas le faire. Le modèle de 1,5 milliard de paramètres ne suit pas cette consigne. Hypothèse non testée :
le squelette du prompt « standard » ancre le format de la réponse (fonctions `test_...` directement), ce que l'absence de squelette ne fait pas.

### Observation sur le bras de contrôle « squelette + correction » (sans génération)

Sur « dev » : 9 tests sur 10 passent, 1 sur 10 détecte les 3 bugs, score de détection moyen 0,23, pour 7 appels et 45,9 s au total.
À titre de comparaison (run « standard », mêmes 10 fonctions) : génération puis correction donne 0,30 en single et 0,40 en multi, pour environ 173 s et 261 s.
La génération apporterait donc de +0,07 à +0,17 de score de détection pour 4 à 6 fois plus de temps. Ce n'est **pas démontré** (10 fonctions) : à confirmer sur « test ».
Les tests de ce bras ont souvent une seule assertion : ils passent, mais détectent peu de bugs. Le nombre de tests qui passent seul ne doit donc pas servir de critère de qualité.

### Suite

Code et prompts figés (avant le 28 décembre), puis « test » une seule fois pour « standard » et « guided2 » (règle 5), avec le bras « squelette + correction ».

---

## Ablation du contexte « complet contre réduit » (12 décembre, écrite avant tout run)

Ce texte est poussé sur GitHub **avant** que l'ablation ne tourne avec le vrai modèle. Aucun résultat de cette ablation n'existe au moment de l'écrire.

### Question

Montrer au modèle moins de code, pour générer des tests, fait-il économiser des tokens sans dégrader la détection de bugs ?

### Les trois contextes

| Contexte | Ce que le modèle voit | Statut |
|---|---|---|
| `full` | le code complet de la fonction | référence, celui de toutes les mesures précédentes |
| `reduced` | les signatures seules, sans docstring (`reduce_context`, inchangé depuis le début) | comparaison principale |
| `reduced_doc` | les signatures et les docstrings, sans le corps | **exploratoire** : sert à comprendre ce qui compte, ne décide rien |

L'analyse statique voit toujours le code complet, quel que soit le contexte. Le squelette de test (noms de fonctions, nombre d'arguments) est construit
sur le code complet dans les trois cas.

### Ce qui est fixé

- **Prompts :** « standard » (empreinte `e2b99169406f`). Le contexte ne change que le code inséré dans le prompt.
- **Code des réductions :** empreinte `b1780d0570f6` (`reduce_context` et `reduce_context_doc`), vérifiée par un test. **Aucune modification après avoir vu un résultat.**
- **Modèle et décodage :** Run 1 en bf16, décodage déterministe, 512 tokens maximum (contrôle 7/7 avant le run).
- **Jeu :** « dev » (10 fonctions, 3 bugs chacune). **Pas de relance sur « test »** : ce jeu reste réservé à la mesure finale.
- **Génération seule, sans boucle de correction** : la correction voit le code complet de la fonction et masquerait l'effet du contexte.
- **Modes :** single-agent et multi-agent. En multi-agent, l'agent d'analyse et l'agent de tests voient le même contexte réduit.
- **Un seul run par contexte** (le décodage est déterministe).

### Mesures

Principale : **score de détection moyen** par fonction (part des 3 bugs détectés, 0 si le test échoue sur le code correct), comparé à `full` par paires avec le test des signes.
Secondaires : tests qui passent sur le code correct, tokens d'entrée et de sortie moyens, latence. Contrôle d'intégrité : le bras `full` doit redonner exactement les scores de
`v2_dev.json` (génération seule), sinon l'ablation n'est pas interprétée.

### Hypothèses (écrites avant le run)

- **H1 :** `reduced` baisse le score de détection moyen dans les deux modes, parce que le modèle ne voit plus ni le corps de la fonction ni la description de son comportement (les docstrings du jeu v2).
- **H2 :** `reduced` baisse les tokens d'entrée moyens dans les deux modes. La baisse est limitée par la part fixe du prompt (consignes et squelette), qui ne dépend pas du contexte.
- **H3 (exploratoire) :** `reduced_doc` retrouve une partie du score perdu par `reduced`, avec une économie de tokens intermédiaire.

### Règle de décision

`reduced` est présenté comme un **mode économique optionnel** seulement si son score de détection moyen n'est **pas inférieur** à celui de `full` dans les deux modes **et** si ses tokens d'entrée baissent.
Sinon, il est rapporté comme dégradant la qualité, et `full` reste le contexte par défaut. Le résultat de `reduced_doc` ne change pas ce défaut.
Une différence avec p > 0,05 est écrite comme « non démontrée », jamais comme une égalité.

### Ce que cette ablation ne mesure pas

- Seule la **génération de tests** est mesurée. Les contextes réduits des agents d'analyse, de documentation et de revue ne le sont pas (en multi-agent, l'analyse voit le contexte réduit, mais seul le score des tests est évalué).
- Une seule façon de réduire (signatures, avec ou sans docstring). Le résultat ne dit rien sur d'autres réductions (résumé, sélection de fonctions voisines).
- 10 fonctions courtes, un modèle, un jeu écrit par nous : les différences moyennes ne se généralisent pas sans réserve.
- Le travail de A sur la réduction de tokens porte sur d'autres tâches et d'autres mesures : ses résultats ne sont pas réutilisés ici. À confirmer avec A pour que le rapport ne présente pas deux ablations de contexte contradictoires sans explication.

---

## Amendement 3 (12 décembre, après l'ablation du contexte sur « dev »)

Run : commit `6c99ab5`, prompts « standard » (`e2b99169406f`), réductions de contexte `b1780d0570f6`, Run 1 en bf16 (contrôle 7/7), `langgraph 1.2.17` sur Kaggle,
génération seule sur les 10 fonctions de « dev ». Le bras `full` reproduit les scores de `v2_dev.json`. Aucun changement du code, des prompts ou des réductions entre le pré-enregistrement et le run.

### Résultat (score de détection moyen, génération seule)

| Contexte | single | multi | Tokens d'entrée (single / multi) |
|---|---|---|---|
| `full` | 0,30 | 0,37 | 281,4 / 679,6 |
| `reduced` | 0,10 | 0,20 | 197,0 (−30,0 %) / 482,9 (−28,9 %) |
| `reduced_doc` | 0,10 | 0,17 | 232,6 (−17,3 %) / 605,6 (−10,9 %) |

Test des signes contre `full` : p = 0,125 et 0,375 pour `reduced` (single, multi) ; p = 0,25 et 0,25 pour `reduced_doc`. Aucune différence n'est démontrée.

### Hypothèses

- **H1** (le contexte réduit baisse le score) : observée dans le sens, dans les deux modes, non démontrée (p ≥ 0,125).
- **H2** (il baisse les tokens d'entrée) : confirmée, environ −30 % pour `reduced`.
- **H3** (`reduced_doc` retrouve une partie du score perdu) : **non confirmée** (0,10 contre 0,10 en single ; 0,17 contre 0,20 en multi).

### Décision (règle pré-enregistrée)

Le score de `reduced` est inférieur à celui de `full` dans les deux modes : **`reduced` n'est pas retenu comme mode économique ; `full` reste le contexte par défaut.** Le résultat de `reduced_doc` ne change pas ce défaut.

### Réserves à citer dans le rapport

- L'économie en tokens d'entrée (−30 %) devient −14 % (single) et −23 % (multi) en comptant les tokens de sortie, qui ne baissent pas : le modèle recopie dans le test une fonction qu'il invente. La latence ne baisse pas de façon fiable.
- Seule la génération de tests est mesurée, avec une seule façon de réduire le contexte, un modèle, un décodage déterministe et 10 fonctions courtes. La différence entre contextes n'est pas démontrée.
- Cette ablation n'a **pas** été relancée sur « test » : ce jeu reste réservé à la mesure finale.
- A avait pré-enregistré une expérience analogue (E2 dans `TOKEN_OPT_PREREGISTRATION.md`) sans la réaliser. Cette ablation est la seule mesure de la réduction de contexte du rapport.

---

## Mesure finale sur « test » (12 décembre, écrite avant tout run sur « test »)

Ce texte est poussé sur GitHub avant le premier run sur « test ». Aucun résultat sur ce jeu n'existe au moment de l'écrire.

### Ce qui est lancé

Les 20 fonctions du jeu « test » (3 bugs chacune), avec la génération de tests suivie de la boucle de correction (2 tours au plus) :
1. prompt **« standard »**, modes single-agent et multi-agent, plus le bras de contrôle « squelette + correction » ;
2. prompt **« guided2 »**, mêmes modes et même bras.

Chaque variante est lancée **une seule fois**, dans son propre notebook, avec `evaluate_final(llm, variant)` : le script vérifie les empreintes des prompts
(`e2b99169406f` pour « standard », `088fe81c0181` pour « guided2 ») et du code des contextes (`b1780d0570f6`), vérifie que le jeu v2 est valide, et refuse de relancer si le fichier de résultats existe.
Modèle : Run 1 en bf16, contrôle 7/7 avant le run, via le backend `a6e3907`. Contexte : `full`.

### Questions, mesures et hypothèses (écrites avant le run)

| Question | Mesure principale | Hypothèse |
|---|---|---|
| Q1. Single-agent ou multi-agent ? | score de détection moyen, génération seule, comparaison par paires (test des signes) ; secondaire : après correction | pas de différence démontrée, comme sur « dev » (p = 1,0) ; le multi coûte environ 2 fois plus d'appels, de tokens et de temps |
| Q2. La génération apporte-t-elle quelque chose ? | score de détection après correction, génération + correction contre squelette + correction, par fonction (test des signes), pour chaque mode | génération + correction est supérieure au squelette + correction (sur « dev » : +0,07 à +0,17, non démontré) |
| Q3. « guided2 » est-il meilleur que « standard » ? | règle 2 d'origine, sur la génération seule : retenu seulement si son score est supérieur dans les deux modes et si ses tests passants ne baissent pas | « standard » reste au moins aussi bon |

Coût : latence, tokens et coût estimé par fonction (`agents/cost.py`, formule de A, tarif horaire **indicatif** à remplacer par un tarif cité dans le rapport).

### Règles

- **Tout est rapporté, quel que soit le résultat.** Une différence avec p > 0,05 est écrite « non démontrée », jamais comme une égalité.
- **Six comparaisons** (3 questions, 2 modes pour Q2 et Q3, plus Q1) : les p-valeurs ne sont pas corrigées. Un p entre 0,008 (seuil de Bonferroni pour 6 tests) et 0,05 est un indice, pas une preuve.
- **Aucun réglage sur « test ».** Si un défaut du jeu est découvert après le run, il est rapporté comme limite ; on ne retire pas de fonction pour améliorer un score.
- **Run interrompu :** un run qui s'arrête avant d'avoir écrit son fichier n'a produit aucun résultat et peut être relancé tel quel. Relancer alors que le fichier existe (`force=True`) doit être justifié dans le rapport.
- **Gel du code :** chaque fichier de résultats enregistre l'empreinte des fichiers de `agents/` qui influencent la mesure (`agents/provenance.py`, liste `FROZEN_FILES`) et le commit.
  Avant le rendu, `python -m agents.provenance app/docs/data/v2_test.json` doit afficher ✅. Sinon, le rapport indique quels fichiers ont changé depuis la mesure, ou la mesure est refaite avec une justification.

### Ce que cette mesure ne permettra pas de dire

Elle porte sur 20 fonctions courtes écrites par nous, un modèle de 1,5 milliard de paramètres, un décodage déterministe (aucune variabilité mesurée) et la génération de tests seulement.
Le bras « squelette + correction » est calculé dans chaque run ; il sert à comparer des chaînes complètes, pas à départager des prompts.

---

## Amendement 4 (13 décembre 2026, avant toute mesure sur « test ») : durcissement de sécurité

Suite au test d'injection de C (Fati), nous avons modifié le filtre d'injection, ajouté `hardening.py` (garde de sortie, neutralisation de `'''`, rappel anti-injection conditionnel) et ajouté un rappel aux prompts de revue et de documentation.

- **Aucun prompt mesuré n'a changé.** Le prompt d'analyse est volontairement inchangé : en mode multi-agent, son résumé est transmis à l'agent de tests. Les empreintes des prompts de génération de tests (`standard` `e2b99169406f`, `guided2` `088fe81c0181`) et le test qui compare les prompts de Q3 à l'expérience d'origine passent toujours.
- **Effet attendu sur les mesures : nul** pour du code ordinaire. La garde de sortie ne touche qu'un résumé réduit à moins de deux mots ou à un objet JSON ; l'écart de tokens de sortie entre multi et single dans les runs « standard » (au moins environ 36 tokens par fonction) indique que les résumés réels sont de la prose. C'est un indice indirect : les résumés d'analyse n'ont pas été conservés dans les fichiers de résultats.
- Les mesures « dev » déjà faites ont été obtenues avant ce changement ; la mesure sur « test » se fera avec le code durci. Si un résumé réel était écarté par la garde, la trace du pipeline le signale (`suspicious_output`).
