# Lecture des résultats de `bug_detection.md`

Modèle : Qwen2.5-Coder-1.5B-Instruct avec l'adaptateur Run 1, bfloat16, GPU Kaggle (d'après le journal de chargement).

- Le détecteur répond « CORRECT » aux 40 codes : aucun bug détecté, sous la référence « toujours bug » (F1 66,7 %).
- L'analyse statique ne vise pas les erreurs de logique : son score nul est attendu.
- Observation après coup : certaines réponses de l'agent décrivent ce que dit la docstring et non ce que fait le code (réponses 2, 24, 35).
- Limites : un seul prompt, un seul lancement, 20 fonctions courtes, bugs injectés. L'agent d'analyse a été noté à la main.