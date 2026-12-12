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
