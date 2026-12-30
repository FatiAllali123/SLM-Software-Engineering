# E2 : contexte complet contre contexte réduit, par agent

Pré-enregistrement. À commiter **avant** tout run.

## 1. Question
Réduire le contexte montré au modèle économise-t-il des tokens sans dégrader la qualité, agent par agent ?

## 2. Conditions
- **F (complet)** : le code entier.
- **R (réduit)** : `reduce_context` (signatures seules), sans modification du code gelé.

## 3. Périmètre

| Agent | Mesure | Qualité |
|---|---|---|
| Génération de tests | Déjà faite (STATUS_AGENTS 5.6, 10 fonctions « dev ») | Score de détection |
| Analyse | À faire | Note manuelle du résumé |
| Revue | À faire | Note manuelle du résumé |
| Documentation | À faire | Note manuelle de la documentation |
| Débogage | À faire | Tests qui passent, score de détection |
| DevOps | **Exclu** : les signatures n'ont pas de sens pour un Dockerfile ou un log | |

Pour l'analyse et la revue, les problèmes détectés et le verdict viennent de l'analyse statique, qui voit toujours le code complet. Seul le résumé du modèle peut changer.

## 4. Données et exécution
- Les 20 fonctions « test » du jeu v2. Elles ont déjà servi à mesurer la génération de tests, mais pas à régler ces agents.
- Documentation : les docstrings sont retirées de l'entrée dans les deux conditions (sinon l'agent ne génère rien).
- Débogage : mêmes tests de départ pour F et R, pris parmi les tests de `v2_test.json` qui échouent sur le code correct. Seul le code placé dans le prompt est réduit ; les tests s'exécutent contre le code complet. 2 tours au maximum.
- Mode single-agent, Run 1 en bf16, température 0, mêmes prompts, une seule session.
- Nouveau script séparé (`agents/evaluate_e2.py`) : aucun fichier surveillé n'est modifié.
-Débogage : les copies du code visé sont retirées des tests de départ, dans les deux conditions

## 5. Mesures
Tokens d'entrée et de sortie, latence, qualité.

**Note manuelle (aveugle : F et R mélangés, condition cachée)** :
- 2 : correct et complet ;
- 1 : partiellement correct ou vague ;
- 0 : faux ou invente un comportement.

Score par agent = moyenne des notes divisée par 2.

## 6. Règle de décision (par agent)
R est retenu seulement si les trois conditions sont vraies :
- **C1** : tokens d'entrée ≤ 70 % de F ;
- **C2** : score moyen inférieur à F de 0,10 au maximum ;
- **C3** : pas de dégradation significative (test des signes apparié, p < 0,05).

La latence est rapportée sans critère.

## 7. Limites déclarées
Fonctions courtes écrites par nous, un seul modèle, une seule exécution, un seul correcteur, une seule façon de réduire. Une différence non significative ne prouve pas l'équivalence.

## 8. Relation avec l'E2 de A
L'E2 de `TOKEN_OPT_PREREGISTRATION.md` (correction de bugs, F/R1/R2) n'est pas exécutée sous cette forme. La présente expérience est distincte et doit être citée comme telle.
