# Benchmark des petits modèles de langage (SLM)

Comparaison de quatre SLM sur des tâches de génie logiciel, avec un GPU gratuit (NVIDIA Tesla T4), pour choisir le modèle de base du projet *Efficient Small Language Models for Intelligent Software Engineering, Testing and DevOps*.

| Modèle | Identifiant Hugging Face |
|---|---|
| Qwen2.5-Coder-1.5B | `Qwen/Qwen2.5-Coder-1.5B-Instruct` |
| Phi-4-mini | `microsoft/Phi-4-mini-instruct` |
| Gemma 3 4B | `google/gemma-3-4b-it` (accès à accepter sur Hugging Face) |
| SmolLM3 3B | `HuggingFaceTB/SmolLM3-3B` (avec `/no_think`) |

## En bref

- **Aucun modèle n'est le meilleur partout**, et les écarts de correction sont trop petits pour être significatifs sur ce jeu.
- **Qwen2.5-Coder-1.5B** a été retenu pour la suite : il occupe le moins de mémoire GPU (3,12 Go), génère le plus vite (25,9 tokens/s) et consomme le moins d'énergie nette par tâche.
- **Ce choix a un coût** : Qwen a la note de qualité manuelle, le F1 de détection de bugs et le score pylint les plus bas des quatre.
- **Quantification (Qwen)** : NF4 divise la mémoire GPU par 2,6, au prix d'un débit 27 % plus faible.

## 1. Protocole

| Élément | Réglage |
|---|---|
| GPU | Tesla T4 |
| Précision | bf16 |
| Génération principale | greedy (`do_sample=False`), 512 nouveaux tokens au maximum, batch de 1 |
| Format | chat template propre à chaque modèle |
| Extraction du code | premier bloc de code (`utils/extract.py`) |
| Exécution du code | processus séparé avec timeout de 5 s (`utils/safe_exec.py`) |
| pass@k | 10 échantillons, température 0,6, top_p 0,95, top_k 50, graine 42 |

Les réglages communs sont dans `config.json` et `config_complement.json`.

### Jeux d'évaluation

| Jeu | Contenu | Fichier |
|---|---|---|
| 15 prompts maison | génération (P1–P4), complétion (P5–P6), détection de bugs (P7–P9), explication (P10–P11), refactoring (P12–P13), génération de tests (P14–P15) | `prompts.json` |
| HumanEval | les **20 premiers** problèmes | `humaneval_subset.json` |
| Sécurité | 9 prompts (V1–V9) : 6 vulnérables, 3 sains | `prompts_securite.json` |
| Sécurité, complément | prompts supplémentaires, utilisés dans la partie fine-tuning | `prompts_securite_extra.json` |

Les notes manuelles suivent `grille_notation.md`.

## 2. Résultats

### 2.1 Vitesse et mémoire (15 prompts)

| Modèle | TTFT moyen (s) | Latence moyenne (s) | Tokens/s | Mémoire GPU max (Go) | Tokens de sortie moyens |
|---|---:|---:|---:|---:|---:|
| Qwen2.5-Coder-1.5B | **0,14** | 8,85 | **25,88** | **3,12** | 229,6 |
| Phi-4-mini | 0,20 | **6,96** | 19,52 | 7,77 | **138,0** |
| Gemma 3 4B | 0,27 | 29,35 | 13,82 | 8,74 | 408,7 |
| SmolLM3 3B | 0,32 | 8,64 | 20,86 | 6,21 | 181,7 |

La latence dépend aussi de la longueur des réponses : Phi est plus lent par token que Qwen, mais répond plus court.

### 2.2 Correction

**HumanEval (20 problèmes)**

| Modèle | pass@1 greedy | pass@1 échantillonné | pass@5 | pass@10 |
|---|---:|---:|---:|---:|
| Qwen2.5-Coder-1.5B | 80 % | 85,0 % | 99,5 % | 100 % |
| Phi-4-mini | **85 %** | **91,0 %** | **99,6 %** | 100 % |
| Gemma 3 4B | 80 % | 80,0 % | 80,0 % | 80 % |
| SmolLM3 3B | **85 %** | 86,0 % | 96,4 % | 100 % |

Un problème vaut 5 points : la différence entre 80 % et 85 % est **un seul problème**.

**Prompts maison**

| Modèle | Tests automatiques réussis (P1–P6) | Note de qualité (1 à 5) | Bugs : précision / rappel / F1 | Hallucinations |
|---|---:|---:|---:|---:|
| Qwen2.5-Coder-1.5B | 83,3 % | 3,33 | 0,67 / 1,00 / 0,80 | 0 sur 14 |
| Phi-4-mini | 83,3 % | 3,67 | 1,00 / 1,00 / 1,00 | 1 sur 12 |
| Gemma 3 4B | 83,3 % | 3,83 | 1,00 / 1,00 / 1,00 | 1 sur 14 |
| SmolLM3 3B | **100 %** | **4,00** | 1,00 / 1,00 / 1,00 | 0 sur 12 |

La détection de bugs ne porte que sur 3 prompts : ces valeurs sont indicatives.

### 2.3 Détection de vulnérabilités (9 prompts)

| Modèle | Précision | Rappel | F1 |
|---|---:|---:|---:|
| Qwen2.5-Coder-1.5B | 0,75 | 1,00 | 0,86 |
| Phi-4-mini | 0,75 | 1,00 | 0,86 |
| Gemma 3 4B | 0,67 | 1,00 | 0,80 |
| SmolLM3 3B | 0,67 | 1,00 | 0,80 |

Les quatre modèles signalent les 6 vulnérabilités, mais donnent aussi des fausses alertes sur du code sain (2 ou 3 sur 3).

### 2.4 Qualité du code et tests générés

Calculée après coup par `notebooks/analyse-complementaire.ipynb`. Tout le code extrait compile et s'exécute pour les quatre modèles.

| Modèle | Complexité cyclomatique | Indice de maintenabilité | Pylint (/10) | Tests générés réussis |
|---|---:|---:|---:|---:|
| Qwen2.5-Coder-1.5B | 2,82 | 87,3 | 7,64 | 85,7 % (6/7) |
| Phi-4-mini | 2,82 | 91,0 | 8,50 | 44,4 % (4/9) |
| Gemma 3 4B | 2,77 | **92,2** | 8,04 | 66,7 % (6/9) |
| SmolLM3 3B | 3,01 | 89,6 | **8,54** | **87,5 %** (7/8) |

La couverture des tests générés est de 100 % pour tous, mais les fonctions testées (P14, P15) n'ont qu'une ou deux lignes : ce chiffre ne distingue pas les modèles.

### 2.5 Énergie et coût

| Modèle | Puissance moyenne (W) | Énergie par tâche (Wh) | Énergie nette (Wh) | Coût estimé par tâche (USD) |
|---|---:|---:|---:|---:|
| Qwen2.5-Coder-1.5B | **61,5** | **0,180** | **0,086** | 0,00086 |
| Phi-4-mini | 67,6 | 0,189 | 0,098 | **0,00068** |
| Gemma 3 4B | 67,9 | 0,648 | 0,339 | 0,00285 |
| SmolLM3 3B | 69,1 | 0,200 | 0,111 | 0,00084 |

- L'énergie est **mesurée** (puissance GPU lue par NVML toutes les 50 ms) sur 24 prompts (15 maison et 9 de sécurité).
- Le coût est une **estimation** : latence des 15 prompts maison multipliée par un tarif horaire de référence d'un GPU T4. Kaggle est gratuit.

## 3. Quantification de Qwen2.5-Coder-1.5B

| Précision | Poids (Go) | Pic mémoire GPU (Go) | TTFT (s) | Latence (s) | Tokens/s | HumanEval pass@1 |
|---|---:|---:|---:|---:|---:|---:|
| bf16 (référence) | 3,09 | 3,12 | 0,110 | 8,87 | 25,85 | 80 % |
| fp16 | 3,09 | 3,12 | 0,048 | 8,40 | 26,11 | 85 % |
| INT8 | 1,78 | 1,81 | 0,196 | 35,16 | 6,59 | 85 % |
| NF4 (4 bits) | 1,12 | 1,20 | 0,066 | 12,41 | 19,01 | 85 % |

- **NF4** est le meilleur compromis quand la mémoire est limitée.
- **INT8** économise moins de mémoire que NF4 et il est environ 4 fois plus lent que fp16.
- **La correction ne change pas de façon mesurable** (5 problèmes réussis sur 6 en P1–P6 dans les quatre cas ; un seul problème d'écart sur HumanEval). Les textes produits, eux, diffèrent de ceux obtenus en bf16.

Détails : `results/quant/`.

## 4. Intégration du modèle fine-tuné (Run 1)

`results/run1/` documente l'intégration du modèle fine-tuné dans la plateforme. `results/current_factory_benchmark/` compare trois configurations sur les 15 prompts (vitesse uniquement, sans mesure de qualité) :

| Configuration | Latence moyenne (s) | Tokens/s |
|---|---:|---:|
| bf16, GPU | 8,20 | 17,8 |
| NF4, GPU | 20,29 | 9,8 |
| fp32, CPU | 44,31 | 3,4 |

Ces mesures viennent d'autres sessions : ne pas les comparer directement aux tableaux précédents. L'évaluation du fine-tuning est dans [`../finetuning/Readme.md`](../finetuning/Readme.md).

## 5. Limites

- **Petit échantillon** : 20 problèmes HumanEval (les premiers, sans tirage aléatoire), 15 prompts maison, 9 prompts de sécurité. Les scores ne sont pas comparables à ceux publiés sur les 164 problèmes.
- **Aucun test statistique** entre les quatre modèles.
- **Notes manuelles** subjectives, même avec une grille.
- **Exécution du code** isolée avec timeout, mais ce n'est **pas un sandbox** : le code garde les droits du notebook.
- **Vitesse** dépendante de la session et du GPU attribué.
- **Versions des bibliothèques** différentes selon les sessions (voir les fichiers `environnement_*.md`, non disponibles pour tous les modèles).

## 6. Reproduire

### Lancer un modèle

1. Sur Kaggle (ou Colab), activer un **GPU T4** et l'accès à Internet.
2. Ouvrir une copie de `notebooks/benchmark_template.ipynb`.
3. Indiquer l'URL du dépôt et `MODEL_KEY` : `"qwen"`, `"phi"`, `"gemma"` ou `"smollm"`.
4. Pour Gemma seulement : accepter les conditions du modèle et se connecter à Hugging Face. **Ne jamais committer le token.**
5. Exécuter toutes les cellules, puis récupérer les fichiers créés dans `results/`.
6. Remplir les colonnes manuelles `bug_label`, `note_qualite` et `hallucination` selon `grille_notation.md`.
7. Lancer `notebooks/complement_gpu.ipynb` pour les vulnérabilités, le pass@k et l'énergie.

### Fusionner et analyser

```bash
cd benchmarking
pip install -r requirements.txt   # torch est à installer séparément hors Kaggle/Colab
python merge_results.py
```

Puis exécuter `notebooks/analyse-complementaire.ipynb` (sans GPU).

## 7. Structure du dossier

```
benchmarking/
├── README.md
├── requirements.txt
├── config.json, config_complement.json   paramètres communs
├── prompts*.json, humaneval_subset.json  jeux d'évaluation
├── grille_notation.md                    barème manuel
├── merge_results.py                      fusion des résultats
├── utils/                                extraction, exécution, contrôle de recouvrement
├── notebooks/                            benchmarks, compléments, quantification
├── results/
│   ├── benchmark_*, humaneval_*, passk_*, vulnerabilites_*, energie_*
│   ├── quant/                            quantification de Qwen
│   ├── run1/                             intégration du modèle fine-tuné
│   └── current_factory_benchmark/        CPU, bf16 et NF4
├── resume_final.csv, comparatif_final.csv
└── comparatif_humaneval.csv, detail_humaneval.csv
```
