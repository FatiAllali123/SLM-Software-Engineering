# Détection de bugs : précision, rappel, F1

Modèle : RealLLMClient. 40 codes (20 avec bug). Réponses sans verdict : 0.

| Méthode | Précision | Rappel | F1 | VP | FP | FN | VN |
|---|---|---|---|---|---|---|---|
| analyse statique | 0.0 % | 0.0 % | 0.0 % | 0 | 0 | 20 | 20 |
| détecteur (modèle) | 0.0 % | 0.0 % | 0.0 % | 0 | 0 | 20 | 20 |
| combiné | 0.0 % | 0.0 % | 0.0 % | 0 | 0 | 20 | 20 |
| référence : toujours bug | 50.0 % | 100.0 % | 66.7 % | 20 | 20 | 0 | 0 |
| agent d'analyse (noté à la main) | 0.0 % | 0.0 % | 0.0 % | 0 | 0 | 20 | 20 |
