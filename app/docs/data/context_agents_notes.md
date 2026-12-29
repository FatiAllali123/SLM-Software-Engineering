# Lecture des résultats de `context_agents.md`

Modèle : Qwen2.5-Coder-1.5B-Instruct avec l'adaptateur Run 1, bfloat16, GPU Kaggle (d'après le journal de chargement). La ligne « Modèle » du fichier généré est vide car le script n'a pas enregistré le nom. `torchao` désinstallé avant le lancement.

- H1 (moins de tokens d'entrée) : confirmée, de 27 à 41 %. Pour la documentation, la sortie s'allonge : total +2 %, latence +34 %.
- H2 (plus de noms inventés) : non démontrée. Après vérification manuelle : un cas par agent en réduit, aucun en complet (`sort`, `max1`, `max2` sont de fausses alertes).
- Observation faite après coup (non pré-enregistrée) : en contexte réduit, la documentation ajoute des fonctions inexistantes dans 5 cas sur 20, contre 0 sur 20 en complet.
- Limites : 20 fonctions courtes, un seul lancement, aucun score de qualité.