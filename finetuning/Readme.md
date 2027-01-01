# Fine-tuning de Qwen2.5-Coder-1.5B-Instruct (QLoRA, Unsloth) : une étude expérimentale sous contraintes de ressources

> Partie « fine-tuning » du projet **Efficient Small Language Models for Intelligent Software Engineering, Testing and DevOps**.
> Responsable de cette partie : Mina Bouzid. Les autres parties (service de modèles, API et sécurité, agents LangGraph, interface) sont décrites dans le README racine du dépôt.

| | |
| --- | --- |
| **Statut** | Terminé. Trois entraînements réalisés et évalués, un modèle retenu pour l'assistant |
| **Modèle de base** | `Qwen/Qwen2.5-Coder-1.5B-Instruct` |
| **Méthode** | QLoRA (LoRA r = 16 sur une base 4 bits nf4), Unsloth, TRL, PEFT |
| **Matériel** | GPU Tesla T4 gratuit de Kaggle, un ordinateur portable de 8 Go de RAM pour tout le reste |
| **Règle de travail** | Aucun résultat inventé. Chaque chiffre vient d'un fichier de `results/`. Les critères d'acceptation des expériences sont écrits **avant** de voir les résultats |

---

## Table des matières
1. [Résumé](#1-résumé)
2. [Lien avec le sujet](#2-lien-avec-le-sujet)
3. [Vue d'ensemble de la démarche](#3-vue-densemble-de-la-démarche)
4. [Structure du dossier](#4-structure-du-dossier)
5. [Données d'entraînement](#5-données-dentraînement)
6. [Entraînements : Run 1, Run 2A, Run 3](#6-entraînements--run-1-run-2a-run-3)
7. [Protocole d'évaluation](#7-protocole-dévaluation)
8. [Résultats](#8-résultats)
9. [Discussion et enseignements](#9-discussion-et-enseignements)

11. [Sécurité et intégrité du pipeline](#11-sécurité-et-intégrité-du-pipeline)
12. [Modèle retenu et intégration dans l'assistant](#12-modèle-retenu-et-intégration-dans-lassistant)
13. [Reproduire](#13-reproduire)

15. [Licences, attributions et empreintes](#15-licences-attributions-et-empreintes)

---

## 1. Résumé



| Constat | Mesure |
| --- | --- |
| **Correction du code** | Run 1 : 114/164 contre 116/164 pour le modèle de base sur HumanEval complet (−1,2 point, p = 0,85) : aucune perte mesurable, aucun gain. Le gain apparent de +10 points sur les 20 premiers problèmes était du bruit |
| **Coût** | Réponses plus courtes sur nos 15 prompts variés (−35 % de tokens, latence 8,5 s → 5,9 s, énergie −36 %), **mais pas sur la complétion de code** (HumanEval : +12 % de tokens) |
| **Tâches de génie logiciel** (Run 3, mélange de 10 tâches) | Perte significative en correction (102/164, p = 0,020). L'avantage apparent sur les tests venait du **format imposé** ; quand `unittest` est accepté, le modèle de base écrit plus souvent des tests corrects (50,6 % contre 28,7 %) |
| **Sécurité** | Aucune différence significative. Les deux modèles trouvent peu de failles (5 sur 15 sur le second jeu) et leurs réponses doivent rester consultatives |
| **Quantization** | nf4 : mémoire GPU divisée par 2,6 (1,20 Go contre 3,11 Go), correction inchangée à un problème près, comme pour le modèle de base |
| **Optimisation de prompt** | Aucune variante acceptée : réduire les tokens coûte de 6 à 10 problèmes HumanEval |

**Choix pour l'assistant :** le **Run 1** comme modèle fine-tuné (fp16 ou nf4), avec le modèle de base disponible pour comparaison dans la démo. C'est le seul modèle fine-tuné sans perte de correction mesurable. Les Run 2A, Run 3 et l'adaptateur Run 3 à force réduite sont des résultats négatifs documentés.

![HumanEval sur les 164 problèmes](figures/fig1_humaneval164.png)

---

## 2. Lien avec le sujet

Le sujet demande une étude expérimentale reproductible sur le chemin « SLM → fine-tuning → quantization → optimisation de tokens → agents → tâches de génie logiciel ». Voici ce qui relève de cette partie, et ce qui relève d'autres membres.

| Exigence du sujet | Réalisation dans ce dossier | Section |
| --- | --- | --- |
| Fine-tuning avec Unsloth et LoRA/QLoRA | QLoRA avec Unsloth, trois configurations (Run 1, 2A, 3). Une variante PEFT différente (LoRA 16 bits) n'a pas été testée | 6 |
| Ablation : modèle de base contre modèle fine-tuné | HumanEval complet, 15 prompts, sécurité, benchmark de tâches | 8.1 à 8.7 |
| Ablation : FP16 contre INT8 / INT4 | fp16, INT8 et nf4 pour le modèle de base et le modèle fine-tuné | 8.4 |
| Ablation : prompt standard contre prompt optimisé | Expérience E1, critères préenregistrés | 8.9 |
| Ablation : contexte complet contre réduit, un agent contre plusieurs | Niveau agents, traité par l'équipe. Statut de E2  | rapport d'équipe |
| Mesures : pass@k, taux de réussite des tests, couverture, précision / rappel / F1 de détection de bugs, détection de vulnérabilités, hallucinations, latence, TTFT, tokens/s, mémoire GPU et CPU, tokens, énergie | Toutes mesurées pour le modèle de base et le modèle fine-tuné (pass@k sur 20 problèmes, couverture de lignes et score de mutation sur le benchmark de tâches). Le taux de compilation et d'exécution ainsi que les métriques de complexité et de maintenabilité du code ont été calculés pour le modèle de base par le benchmark commun et n'ont pas été refaits pour le fine-tuné | 8 |
| Sécurité du pipeline : fuite de secrets, chaîne d'approvisionnement, code généré, exécution | Scan de secrets, révisions figées, empreintes, exécution isolée par sous-processus (pas un bac à sable) | 11 |
| Rigueur et reproductibilité | Graines fixées, empreintes SHA-256, versions notées, critères écrits avant les résultats, journal des corrections | 13, 14 |

---

## 3. Vue d'ensemble de la démarche

```mermaid
flowchart LR
    subgraph DATA["Données"]
        S1["Magicoder OSS-Instruct<br/>Python, MIT"]
        S2["OpenCodeInstruct<br/>tests exécutés, CC BY 4.0"]
        S3["CommitPackFT<br/>bugs et refactoring"]
        S4["CyberNative<br/>revue de sécurité"]
        S5["stack-v3-devops<br/>Dockerfile, Actions"]
    end
    DATA --> P["Préparation<br/>décontamination, scan de secrets,<br/>format Qwen, SHA-256"]
    P --> T["Entraînement QLoRA<br/>Unsloth, T4 Kaggle"]
    T --> AD["Adaptateur LoRA"]
    AD --> M["Fusion dans le modèle<br/>bf16 / fp16 / nf4"]
    M --> E["Évaluation identique<br/>pour tous les modèles"]
    E --> G["Notation humaine aveugle<br/>clé séparée"]
    E --> ST["Statistiques<br/>Wilson, McNemar, bootstrap"]
    G --> ST
    ST --> D{"Critères écrits<br/>avant les résultats"}
    D -->|accepté| SV["Service de modèles<br/>de l'assistant"]
    D -->|non accepté| NEG["Résultat négatif<br/>documenté"]
```

### Arbre des expériences et décisions

```mermaid
flowchart TD
    Q["Q1 : le fine-tuning change-t-il les résultats ?"] --> R1["Run 1<br/>6 000 exemples de code, lr 2e-4"]
    R1 --> V1["HumanEval 164 : 114 contre 116<br/>p = 0,85, aucune perte mesurable"]
    V1 --> D1(["Retenu pour l'assistant"])
    R1 --> R2["Run 2A<br/>même recette, lr 1e-4"]
    R2 --> V2["110 sur 164"]
    V2 --> D2(["Non accepté"])
    R1 --> R3["Run 3<br/>mélange de 10 tâches"]
    R3 --> V3["102 sur 164<br/>p = 0,020, perte significative"]
    V3 --> D3(["Non accepté, critère C1"])
    R3 --> SC["Adaptateur à force 0,5<br/>sans entraînement"]
    SC --> V4["110 sur 164, tests<br/>en format libre : -33 points"]
    V4 --> D4(["Non satisfaisant, critère S3"])
    R1 --> E1["E1 : optimisation de prompt"]
    E1 --> V5["tokens réduits,<br/>6 à 10 problèmes perdus"]
    V5 --> D5(["Aucune variante acceptée"])
    classDef good fill:#d4edda,stroke:#54A24B,color:#000;
    classDef bad fill:#f8d7da,stroke:#E45756,color:#000;
    class D1 good;
    class D2,D3,D4,D5 bad;
```



## 4. Structure du dossier

```
finetuning/
├── README.md                           ce document
├── prepare_data.py                     données du Run 1 (décontamination, split, format)
├── prepare_data_run3.py                mélange de tâches du Run 3 (6 sources)
├── RUN3_PREREGISTRATION.md             critères du Run 3, écrits avant l'entraînement
├── RUN3_SCALING_PREREGISTRATION.md     critères de l'adaptateur réduit, écrits avant l'exécution
├── TOKEN_OPT_PREREGISTRATION.md        critères de l'expérience E1, écrits avant l'exécution
├── figures/                            9 figures de ce README (tools/make_figures.py)
├── data/
│   ├── report.json, removed_row_ids.json, SHA256SUMS.txt
│   ├── source_revisions.json, secret_scan_report.json
├── notebooks/
│   ├── dry_run.ipynb, train_run1.ipynb, train_run2a.ipynb, train_run3.ipynb
│   ├── eval_finetuned.ipynb, eval_quant_finetuned.ipynb, eval_humaneval164.ipynb
│   ├── eval_run2a.ipynb, eval_run3.ipynb, eval_se_tasks.ipynb, eval_run3_scaled.ipynb
│   ├── token-opt-e1.ipynb, token-opt-e1-base.ipynb
│   └── executed/                       copies exécutées
├── configs/pip_freeze_finetune.txt     versions de l'environnement d'entraînement
├── results/
│   ├── summary_all_runs.csv            tableau de tous les runs
│   ├── dry_run_report.json, run1_report.json
│   ├── run1/                           évaluation bf16, run de contrôle, notes manuelles (aveugles)
│   ├── quant_ft/, quant_base/          quantization du fine-tuné et du modèle de base
│   ├── humaneval164/                   HumanEval complet, base et fine-tuné
│   ├── security/, security_extra/      notes de sécurité et réponses
│   ├── run2a/                          évaluation du Run 2A
│   ├── run3/                           Run 3, benchmark de tâches (corrigé et avant correction), adaptateur réduit
│   └── token_opt/                      expérience E1
├── serving/load_model.py               chargement du modèle de base ou du Run 1 pour le service de modèles
└── tools/
    ├── se_bench.py, rescore_se.py      benchmark de tâches et re-notation sans GPU
    ├── compare_humaneval.py            comparaison appariée (Wilson, McNemar, bootstrap)
    ├── unblind_and_score.py, unblind_quant.py, security_table.py, score_secextra.py
    ├── check_overlap_extra.py, make_figures.py
```

Non versionnés : `train.jsonl` et `val.jsonl` (les scripts les régénèrent, les empreintes prouvent l'identité), les adaptateurs (environ 67 Mo chacun, voir section 12) et les dossiers de checkpoints.

---

## 5. Données d'entraînement

### 5.1 Run 1 : génération de code

| Élément | Valeur |
| --- | --- |
| Source | `ise-uiuc/Magicoder-OSS-Instruct-75K` (75 197 lignes, 9 langages) |
| Licence (fiche du dataset) | MIT. Les données ont été générées avec GPT-4 : les conditions d'OpenAI peuvent aussi s'appliquer (limite à signaler) |
| Sous-ensemble | Lignes Python uniquement (38 284), car le benchmark est en Python |
| Taille finale | 6 000 exemples d'entraînement et 300 de validation, graine 42 |

**Décontamination** (`data/report.json`). Tout exemple qui recouvre les 164 problèmes HumanEval (énoncé, solution, tests), les prompts P1 à P15 ou les prompts de sécurité est retiré :

```mermaid
flowchart LR
    C["Candidats"] --> F1["Licence permissive<br/>(CommitPackFT, stack-v3-devops)"]
    F1 --> F2["Règle 1 : séquence de 10 tokens<br/>identique à un texte d'évaluation"]
    F2 --> F3["Règle 2 : même nom de fonction<br/>qu'une fonction d'évaluation"]
    F3 --> F4["Scan de secrets<br/>et texte invalide"]
    F4 --> F5["Longueur au plus 2 048 tokens"]
    F5 --> OUT["Tirage avec graine 42<br/>empreinte SHA-256"]
```

| Mesure (Run 1) | Valeur |
| --- | --- |
| Retirés au total | 3 562 (n-gram 3 326, nom 361, les deux 125) |
| Conservés | 34 722 |
| Sensibilité de la règle 1 (n = 8 / 10 / 13) | 11 841 / 3 326 / 1 335 |
| Tokens par exemple | moyenne 523,5 ; médiane 508 ; max 1 698 |

La règle est volontairement conservatrice : un échantillon de 8 fenêtres retirées contenait des motifs de code génériques, pas des copies de solutions. Le script vérifie que le texte d'entraînement commence par le même préfixe que le prompt du benchmark, y compris la phrase système par défaut de Qwen. Il ne **lit** le code des datasets que comme du texte : rien n'est exécuté.

### 5.2 Run 3 : mélange de tâches de génie logiciel

Pour couvrir les tâches du sujet (génération, tests, bugs, refactoring, qualité, vulnérabilités, documentation, DevOps), le Run 3 mélange 6 sources. Toutes les licences ont été lues sur la page de chaque dataset.

| Tâche | Source | Licence | Exemples |
| --- | --- | --- | --- |
| Génération de code | Magicoder, Python (lignes du Run 1) | MIT | 3 000 |
| Tests unitaires | `nvidia/OpenCodeInstruct`, tests validés par exécution | CC BY 4.0 | 1 900 |
| Correction de bugs, refactoring | `bigcode/commitpackft` (dépôts à licence permissive) | MIT (fiche) | 1 139 et 761 |
| Revue de sécurité | `CyberNative/Code_Vulnerability_Security_DPO` (synthétique, moitié vulnérable, moitié sûr) | Apache-2.0 | 336 et 347 |
| Documentation | docstrings retirées de fonctions d'OpenCodeInstruct | CC BY 4.0 | 475 |
| Explication de code | réponses Magicoder suivies d'une explication | MIT | 475 |
| Dockerfile, GitHub Actions | `Helmcode/stack-v3-devops` (spécification dérivée du fichier) | ODC-By | 475 et 475 |

Total : **9 383 exemples d'entraînement et 500 de validation**, environ 4,16 millions de tokens.

![Mélange du Run 3 et décontamination](figures/fig8_run3_data.png)

- **La décontamination compte :** 58 % des candidats de tests d'OpenCodeInstruct (3 503 sur 6 000) et 30 % des candidats de docstrings recouvraient nos textes d'évaluation. Sans ce nettoyage, le modèle aurait vu des problèmes proches de HumanEval.
- Secrets retirés : 5 exemples de commits et 1 de DevOps.
- Les instructions DevOps sont **synthétiques** : une spécification est dérivée automatiquement du fichier, et le modèle apprend à passer de la spécification au fichier.

---

## 6. Entraînements : Run 1, Run 2A, Run 3

| | Run 1 | Run 2A | Run 3 |
| --- | --- | --- | --- |
| Différence | Recette de référence | learning rate 1e-4 au lieu de 2e-4 | Mélange de 10 tâches (9 383 exemples) |
| Méthode | QLoRA nf4, r = 16, alpha = 16, dropout 0, 7 modules de projection (18 464 768 paramètres entraînables, 1,18 %) | idem | idem |
| Optimisation | AdamW 8 bits, 20 pas d'échauffement, graine 42, lot effectif 16 (2 × 8), 1 epoch | idem | idem |
| Précision | fp16 (le T4 n'a pas de bf16 natif), perte calculée sur la réponse seulement | idem | idem |
| Pas | 375 | 375 | 587 |
| Durée (validations incluses) | 41,4 min | 36,2 min | 55,8 min |
| Mémoire GPU maximale | 1,77 Go | 1,77 Go | 1,76 Go |
| Perte de validation finale | 0,306 (300 exemples) | 0,3085 (300 exemples) | 0,294 (500 exemples mixtes, non comparable) |
| Empreinte de l'adaptateur | `02ec1511…` | `c047a5b4…` | `5e945e40…` |
| Critères écrits avant | aucun (premier essai exploratoire) | HumanEval au moins 116 **et** tokens au plus 85 % de la base | C1 : HumanEval au moins 108 ; C2 : amélioration de 5 points sur 2 mesures sur 3 du benchmark de tâches |

![Perte de validation](figures/fig7_training_loss.png)

Pour le Run 1, environ 80 % de la baisse de perte a lieu pendant les 125 premiers pas. **Lecture prudente :** la perte est mesurée sur des données du même type que l'entraînement. Elle montre que le modèle s'adapte à leur style, pas qu'il est meilleur sur notre benchmark.

**Environnement d'entraînement :** Python 3.13.16, torch 2.11.0+cu130, Unsloth 2026.11.3, TRL 1.15.0, transformers 5.17.0, peft 0.21.2, bitsandbytes 0.50.2 (liste complète : `configs/pip_freeze_finetune.txt`). Un plafond de **trois entraînements** a été fixé avant le Run 2A, pour ne pas choisir le meilleur résultat après coup. Les trois sont utilisés et tous sont rapportés.

---

## 7. Protocole d'évaluation

```mermaid
flowchart LR
    AD["Adaptateur LoRA"] --> M["Fusion dans le modèle<br/>de base, bf16"]
    BASE["Modèle de base<br/>(run de contrôle)"] --> G
    M --> G["Génération<br/>greedy, 512 tokens maximum"]
    G --> A1["HumanEval 164<br/>tests officiels"]
    G --> A2["15 prompts :<br/>tokens, latence, énergie"]
    G --> A3["Benchmark de tâches :<br/>bugs, tests, mutants, Docker, Actions"]
    G --> A4["Sécurité V1 à V39"]
    A4 --> H["Notation humaine aveugle<br/>clé séparée"]
    A1 --> ST["Wilson, McNemar exact,<br/>bootstrap apparié"]
    A3 --> ST
    H --> ST
```

- **Même code que le benchmark du groupe** : seules les cellules de chargement du modèle changent. Décodage greedy, 512 nouveaux tokens au plus ; pass@k par échantillonnage (T = 0,6, top_p = 0,95, top_k = 50, n = 10, graine 42, sur 20 problèmes).
- **Modèle principal : bf16, adaptateur fusionné** dans les poids (même profil de vitesse que la base). L'adaptateur est entraîné sur une base 4 bits puis appliqué à une base bf16, un décalage habituel avec QLoRA.
- **Run de contrôle :** le modèle de base passe dans le même notebook et le même environnement. Ses sorties sont identiques mot pour mot à la mesure d'origine (20 HumanEval, 15 prompts, 9 prompts de sécurité, pass@k).
- **Mémoire GPU :** mesurée dans une session neuve (une première exécution avait une mémoire faussée par une erreur de chargement). La seconde exécution reproduit la première mot pour mot.
- **Notation manuelle aveugle :** réponses du modèle de base et du modèle fine-tuné mélangées et anonymisées, notées par des membres qui n'ont pas entraîné le modèle, selon `benchmarking/grille_notation.md`. La clé n'est ouverte qu'après la notation. Des réponses déjà notées servent d'ancres pour mesurer l'accord entre correcteurs.
- **Statistiques :** intervalles de Wilson à 95 % pour les taux, test de McNemar exact pour les comparaisons appariées, bootstrap apparié à 95 % (10 000 tirages) pour les différences. **Règle :** un gain n'est réel que si l'intervalle de la différence exclut 0 et p < 0,05.

---

## 8. Résultats

### 8.1 Correction du code : HumanEval complet (164 problèmes, greedy)

| Modèle | Réussis | Taux | Différence contre la base (intervalle à 95 %) | McNemar exact |
| --- | --- | --- | --- | --- |
| Base | 116/164 | 70,7 % | | |
| **Run 1** | 114/164 | 69,5 % | −1,2 points (−7,3 à +4,9), 12 gagnés, 14 perdus | p = 0,845 |
| Run 2A | 110/164 | 67,1 % | −3,7 points (−9,1 à +1,8), 8 gagnés, 14 perdus | p = 0,29 |
| Run 3, adaptateur × 0,5 | 110/164 | 67,1 % | −3,7 points (−9,8 à +2,4) | p = 0,33 |
| Run 3 | 102/164 | 62,2 % | **−8,5 points (−15,2 à −1,8), 9 gagnés, 23 perdus** | **p = 0,020** |

- Le gain apparent du Run 1 sur les 20 premiers problèmes (18/20 contre 16/20) était un sous-échantillon favorable : sur les 144 autres, le fine-tuné fait 4 problèmes de moins (96 contre 100).
- La perte du Run 3 est **une vraie perte de capacité**, pas un problème de format : 48 erreurs d'assertion parmi 62 échecs, 164 réponses sur 164 avec un bloc de code, aucune tronquée.
- Sur les 20 problèmes : pass@1 / pass@5 / pass@10 en échantillonnage = 85,0 / 99,5 / 100,0 pour les deux modèles, 170 échantillons corrects sur 200 pour chacun.

### 8.2 Coût, vitesse et énergie

![Tokens de sortie moyens](figures/fig2_tokens.png)

| Mesure (15 prompts, T4) | Base | Run 1 | Run 2A | Run 3 |
| --- | --- | --- | --- | --- |
| Tokens de sortie moyens | 229,6 | 149,6 (−35 %) | 154,0 (−33 %) | 94,3 (−59 %) |
| Latence moyenne | 8,51 s | 5,91 s | | |
| Tokens/s | 26,9 | 25,2 | | |
| TTFT | 0,113 s | 0,122 s | | |
| Mémoire GPU maximale | 3,11 Go | 3,11 Go | | |
| Énergie par tâche, brute / nette (24 prompts) | 0,179 / 0,097 Wh | 0,111 / 0,053 Wh | | |

La baisse de latence et d'énergie vient de **réponses plus courtes**, pas d'une génération plus rapide (les tokens/s ne montent pas). **L'économie de tokens dépend du type de tâche.** Sur HumanEval complet, le Run 1 produit en moyenne 183,6 tokens contre 164,1 pour la base (+11,8 %), pour une latence de 7,74 s contre 6,96 s. Le Run 3 produit 156,6 tokens (−4,6 %). Les mesures d'énergie et de coût sont des estimations (le GPU de Kaggle est gratuit).

### 8.3 Notation humaine aveugle (premier jeu : P7 à P15 et V1 à V9)

| Mesure | Base | Run 1 |
| --- | --- | --- |
| Détection de bugs P7 à P9 (précision / rappel / F1) | 0,67 / 1,00 / 0,80 | 0,67 / 1,00 / 0,80 |
| Détection de vulnérabilités V1 à V9 (précision / rappel / F1), notes du premier correcteur | 0,75 / 1,00 / 0,857 | 0,75 / 0,50 / 0,60 |
| Qualité moyenne P10 à P15 (1 à 5) | 4,00 | 4,00 |
| Hallucinations | 0 sur 14 | 2 sur 13, dont une réponse (R12) discutable : `[À COMPLÉTER : décision du correcteur]` |

Les notes de qualité humaines de la base (moyenne 4,00) diffèrent des notes provisoires préparées avec un assistant IA (3,33) : **on retient les notes humaines**. Le Run 1 manque 3 vulnérabilités que la base trouve (clé d'API en dur, injection de commandes, désérialisation `pickle`) et fait mieux sur une fausse alerte : avec seulement 6 prompts vulnérables, un test de signes exact donne p = 0,25, donc **ce n'est pas significatif**.

### 8.4 Quantization du modèle fine-tuné

L'adaptateur est fusionné en fp16 puis quantizé au chargement (nf4 avec double quantization et calcul fp16 ; INT8 avec `load_in_8bit`), comme pour la base.

![Quantization](figures/fig5_quantization.png)

| Variante | Poids (Go) | Mémoire GPU max, base → Run 1 | Tokens/s | Tokens de sortie, base → Run 1 | HumanEval sur 20, base → Run 1 |
| --- | --- | --- | --- | --- | --- |
| bf16 | 3,09 | 3,12 → 3,11 | 25,9 → 25,2 | 229,6 → 149,6 | 16 → 18 |
| fp16 | 3,09 | 3,12 → 3,11 | 26,1 → 26,1 | 219,3 → 148,4 | 17 → 18 |
| INT8 | 1,78 | 1,81 → 1,81 | 6,6 → 6,6 | 231,9 → 144,1 | 17 → 17 |
| nf4 | 1,12 | 1,20 → 1,20 | 19,0 → 19,0 | 235,9 → 177,1 | 17 → 18 |

- **nf4 réduit la mémoire GPU maximale de 3,11 Go à 1,20 Go** (×2,6) pour une correction inchangée à un problème près. INT8 est la variante la plus lente (6,6 tokens/s). La quantization se comporte de la même façon pour le modèle de base et le fine-tuné.
- Le score automatique de P1 à P6 atteint 6/6 en nf4 : c'est un artefact du test de P5 (recherche d'une chaîne fixe, faux échec connu), pas une amélioration.
- Détection de bugs du Run 1 en nf4 (3 prompts seulement) : 0,50 / 0,50 / 0,50 contre 0,67 / 1,00 / 0,80 dans les autres précisions.

### 8.5 Sécurité : détection de vulnérabilités

Deux jeux : les 9 prompts d'origine (6 vulnérables, 3 sûrs) et **30 prompts supplémentaires** écrits par un membre de l'équipe (15 vulnérables V10 à V24, 15 sûrs V25 à V39, chaque snippet sûr étant la version corrigée d'un snippet vulnérable). Règle du second jeu : nommer un mauvais type de faille compte comme manqué (FN) ; inventer une faille sur un code sûr compte comme fausse alerte (FP). Notateurs : `[À COMPLÉTER : qui a noté quelle feuille]`. **Accord entre correcteurs :** 19/20 sur 20 réponses notées deux fois (kappa de Cohen 0,93) ; 17/18 sur les réponses bf16 des 9 prompts d'origine (le désaccord porte sur V6, une réponse qui se contredit).

![Sécurité](figures/fig6_security.png)

**V1 à V9 avec une seule grille de notation** (c'est cette grille qui donne un rappel de 0,33 pour le Run 1 en bf16, au lieu de 0,50 dans le tableau 8.3 : la réponse contradictoire V6 est classée manquée) :

| Modèle | Variante | Précision | Rappel | F1 | TP / FP / FN / TN |
| --- | --- | --- | --- | --- | --- |
| Base | bf16 | 0,75 | 1,00 | 0,857 | 6 / 2 / 0 / 1 |
| Base | fp16 | 0,71 | 0,83 | 0,769 | 5 / 2 / 1 / 1 |
| Base | INT8 | 0,78 | 1,00 | 0,875 | 7 / 2 / 0 / 0 |
| Base | nf4 | 0,63 | 0,83 | 0,714 | 5 / 3 / 1 / 0 |
| Run 1 | bf16 | 0,67 | 0,33 | 0,444 | 2 / 1 / 4 / 2 |
| Run 1 | fp16 | 0,75 | 0,50 | 0,600 | 3 / 1 / 3 / 2 |
| Run 1 | INT8 | 0,75 | 0,50 | 0,600 | 3 / 1 / 3 / 2 |
| Run 1 | nf4 | 0,57 | 0,67 | 0,615 | 4 / 3 / 2 / 0 |

**Prompts supplémentaires V10 à V39 (bf16) :**

| Système | Précision | Rappel | F1 | Exactitude | TP / FP / FN / TN |
| --- | --- | --- | --- | --- | --- |
| Base | 0,33 | 0,33 | 0,33 | 10/30 | 5 / 10 / 10 / 5 |
| Run 1 | 0,39 | 0,33 | 0,36 | 12/30 | 5 / 8 / 10 / 7 |

- Le Run 1 fait mieux sur 5 prompts et moins bien sur 3 (McNemar exact p = 0,73). Sur les 15 paires (vulnérable et son jumeau corrigé), les deux réponses sont justes pour 1 paire de la base et 2 paires du Run 1.
- **Ensemble des 39 prompts (bf16) :** 11 vulnérabilités détectées sur 21 par la base, 7 par le Run 1 (meilleur sur 2, moins bon sur 6, p = 0,29) ; 12 fausses alertes sur 18 codes sûrs pour la base, 9 pour le Run 1.
- **Lecture :** aucune différence statistiquement significative. Le signal initial (perte de détection sur les failles classiques de V1 à V9) n'est pas reproduit sur le second jeu, où les deux modèles sont proches du hasard. **Un modèle de 1,5 milliard de paramètres n'est pas fiable pour cette tâche** : ses réponses de sécurité doivent rester consultatives, complétées par des outils d'analyse statique. Les réponses de sécurité des Run 2A et Run 3 ont été générées mais ne sont pas notées.

### 8.6 Benchmark automatique de tâches de génie logiciel (Run 3 contre base)

Benchmark construit sur les 164 problèmes HumanEval (`tools/se_bench.py`), sans notation humaine :

- **Correction de bugs :** on injecte un vrai bug (détecté par les tests officiels) ; le modèle renvoie la fonction corrigée, jugée par ces tests (145 problèmes).
- **Génération de tests :** validité (tous les `assert` passent sur le code correct), couverture de lignes, score de mutation (les tests valides détectent les bugs injectés). Deux scoreurs : **strict** (des `assert` simples, comme demandé par le prompt) et **indulgent** (`unittest` et `pytest` acceptés, seules les assertions réellement exécutées comptent).
- **Docstrings** (82 problèmes), **Dockerfile** et **GitHub Actions** (20 spécifications chacun, jugées par analyse syntaxique et respect des exigences).
- Mêmes prompts pour tous les modèles, jeu de mutants identique (empreinte `4ab436bd…`). Les scoreurs ont été validés avec des réponses « oracle » dont le résultat est connu (par exemple 145/145 corrections avec la solution d'origine, 0/145 en renvoyant le code bogué).

![Benchmark de tâches](figures/fig4_se_tasks.png)

| Mesure (scoring corrigé) | Base | Run 3 | Différence (intervalle bootstrap apparié à 95 %) |
| --- | --- | --- | --- |
| Correction de bugs (145) | 43,4 % | 49,0 % | +5,5 (−3,4 à +15,2), non significatif |
| Tests valides, `assert` simples imposés | 0,0 % | 28,7 % | +28,7 (+22,0 à +35,4) |
| Score de mutation, même format | 0,0 % | 28,3 % | +28,3 (+20,9 à +35,6) |
| Tests valides, `unittest` et `pytest` acceptés | **50,6 %** | 28,7 % | **−22,0 (−31,7 à −12,2)** |
| Score de mutation, format libre | **45,3 %** | 28,3 % | **−17,0 (−27,1 à −6,9)** |
| Couverture des tests valides, format libre | 98,9 % | 99,1 % | non testée |
| Docstring correcte (code inchangé, au moins 30 caractères) | 22,0 % | 40,2 % | non testée |
| Dockerfile valide / exigences respectées | 100 % / 93,5 % | 100 % / 96,9 % | non testée |
| GitHub Actions valide / exigences respectées | 100 % / 99,4 % | 100 % / 100 % | non testée |
| Tokens de sortie, bugs / tests | 361,4 / 249,8 | 209,2 / 187,4 | non testée |

**Lecture :**
- Le modèle de base écrit des tests `unittest` dans **150 réponses sur 164**, alors que le prompt demandait des `assert` simples. Avec la règle stricte, il est à 0 %. Le Run 3 suit le format demandé (0 `unittest`, 164 réponses avec `assert`). Le critère C2 était donc satisfait par un **effet de format**, pas de qualité.
- Quand le format est libre, **le modèle de base écrit plus souvent des tests corrects** que le Run 3. Les tests du Run 3 sont faux sur la fonction correcte dans 112 cas sur 164.
- Le Run 3 n'est de toute façon pas accepté : son critère C1 (HumanEval au moins 108/164) échoue avec 102/164.

### 8.7 Adaptateur du Run 3 à force réduite (sans nouvel entraînement)

Après le diagnostic du Run 3, la mise à jour LoRA a été multipliée par un coefficient avant la fusion. Un seul coefficient (0,5) a été fixé à l'avance (`RUN3_SCALING_PREREGISTRATION.md`) ; cette expérience est **exploratoire** et a été définie après avoir vu les résultats du Run 3.

![Force de l'adaptateur](figures/fig3_adapter_strength.png)

| Critère (coefficient 0,5) | Résultat | Seuil | Verdict |
| --- | --- | --- | --- |
| S1 : HumanEval 164 | 110/164 ; −3,7 points contre la base (−9,8 à +2,4), p = 0,33 | au moins 108 | satisfait |
| S2 : tests valides au format `assert`, contre la base | 17,7 % contre 0,0 % : +17,7 (+12,2 à +23,8) | au moins +10, intervalle exclut 0 | satisfait |
| S3 : tests valides, format libre, contre la base | 17,7 % contre 50,6 % : −32,9 (−41,5 à −24,4) | borne basse au-dessus de −10 | **non satisfait** |

**Verdict : non satisfaisant** (les trois critères étaient requis). La correction baisse régulièrement avec la force de l'adaptateur (116, 110, 102 pour les coefficients 0, 0,5 et 1). À 0,5, 33 réponses de génération de tests sur 164 s'arrêtent à la limite de 512 tokens (3 pour le Run 3, 11 pour la base) : le modèle intermédiaire produit des listes d'`assert` qui ne se terminent pas. Cette observation n'est pas expliquée.

### 8.8 Synthèse de tous les runs

| Run | Changement | Critère écrit avant l'évaluation | Résultat | Décision |
| --- | --- | --- | --- | --- |
| **Run 1** | 6 000 exemples de code, 1 epoch (375 pas), QLoRA r = 16, lr 2e-4, graine 42 | Aucun (premier essai exploratoire) | HumanEval : 114 contre 116 (p = 0,845) ; 229,6 → 149,6 tokens sur 15 prompts ; sécurité V10 à V39 : 10/30 pour la base, 12/30 pour le Run 1 (p = 0,73) ; rappel inférieur sur V1 à V9 dans les 4 précisions | **Retenu pour l'assistant** (26 novembre) : modèle fine-tuné le plus défendable, sans gain mesurable |
| **Run 2A** | learning rate 1e-4, le reste identique | HumanEval ≥ 116 **et** tokens ≤ 85 % de la base | 110 contre 116 ; tokens 154,0 (67 % de la base) : critère de tokens satisfait, critère de correction non | Non accepté |
| **Run 3** | Mélange de 10 tâches de génie logiciel, 9 383 exemples, empreinte `5e945e40…` | C1 : HumanEval ≥ 108 ; C2 : +5 points sur 2 mesures sur 3 du benchmark de tâches ; les deux requis | 102/164 (p = 0,020) : C1 non satisfait ; tokens 94,3 (41 % de la base) ; C2 satisfait seulement au format imposé | Non accepté |
| **Run 3 × 0,5** | Adaptateur du Run 3 multiplié par 0,5, aucun entraînement | S1 : HumanEval ≥ 108 ; S2 : +10 points de tests au format `assert` ; S3 : tests en format libre pas pires que −10 points | 110/164 (S1 satisfait) ; 17,7 % contre 0,0 % (S2 satisfait) ; 17,7 % contre 50,6 % (S3 non satisfait) | Non satisfaisant |

Le tableau complet des chiffres de HumanEval est dans `results/summary_all_runs.csv`.

### 8.9 Optimisation des tokens (expérience E1 : prompt)

**Question.** Une courte instruction ajoutée au prompt réduit-elle le nombre de tokens de sortie sans dégrader la correction ? L'expérience est préenregistrée dans `TOKEN_OPT_PREREGISTRATION.md` (commit `d24f0e685933447a5d5c3d95a6b4becccf5fd75f`), commité avant tout run.

| Condition | Texte (figé) |
| --- | --- |
| **S** | Prompt standard |
| **O1** | Ajout de « Respond with only the code in a single Python code block. Do not add any explanation. » pour les tâches dont la réponse est du code (les autres tâches restent inchangées) |
| **O2** | Ajout de « Be concise: give the answer first, then use at most three sentences of explanation. » pour toutes les tâches |

**Protocole.** Modèle de base en bf16 (témoin) et Run 1 (adaptateur fusionné, sha256 `02ec1511…`), décodage glouton, 512 tokens au plus, Kaggle Tesla T4, sans message système. Toutes les conditions d'un modèle tournent dans la même session. Jeux de test : les 15 prompts et HumanEval (164 problèmes). Versions des bibliothèques dans `results/token_opt/e1_meta_*.json`.

**Critères préenregistrés** (une variante n'est acceptée que si les trois sont vérifiés) : **T1** tokens de sortie moyens sur les 15 prompts au plus 70 % de S ; **T2** réussites HumanEval-164 au moins celles de S moins 3 ; **T3** réussites automatiques de P1 à P6 au moins celles de S.

![Optimisation de prompt](figures/fig9_token_optimization.png)

| Modèle | Condition | Tokens sortie (15 prompts) | Tokens sortie (HumanEval) | HumanEval réussis | Latence moyenne (15 prompts) | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| Base | S | 229,6 | 164,1 | 116 | 8,61 s | sans objet |
| Base | O1 | 87,0 (×0,38) | 67,4 (×0,41) | 106 (p = 0,110) | 3,33 s | refusé (T2) |
| Base | O2 | 132,9 (×0,58) | 247,8 (×1,51) | 111 (p = 0,442) | 5,02 s | refusé (T2) |
| Run 1 | S | 149,6 | 183,6 | 114 | 5,69 s | sans objet |
| Run 1 | O1 | 74,8 (×0,50) | 124,8 (×0,68) | 106 (p = 0,134) | 2,93 s | refusé (T2) |
| Run 1 | O2 | 134,3 (×0,90) | 207,7 (×1,13) | 109 (p = 0,442) | 5,19 s | refusé (T1 et T2) |

**Conclusion.** Selon les critères préenregistrés, **aucune variante n'est acceptée**, ni pour le Run 1 ni pour la base.
- O1 réduit fortement les tokens et la latence mais fait perdre 8 à 10 problèmes HumanEval. La baisse n'est pas significative prise seule, mais elle va dans le même sens pour les deux modèles.
- O2 est moins efficace et augmente même la longueur des réponses sur HumanEval (+51 % pour la base, +13 % pour le Run 1).
- Le fine-tuning du Run 1 produit déjà des réponses plus courtes que la base sur les mêmes 15 prompts (−35 %) pour 2 problèmes HumanEval de moins (non significatif).
- Les conditions standard reproduisent les mesures précédentes (116 pour la base, 114 pour le Run 1).

**Reproductibilité.** La session de la base a été exécutée deux fois : les 45 réponses (15 prompts × 3 conditions) sont identiques mot pour mot, mais la latence moyenne varie d'environ 7 % entre les deux sessions (S : 9,28 s contre 8,61 s). Les différences de latence inférieures à environ 10 % ne sont donc pas interprétées. Fichiers de la seconde session : `results/token_opt/base_repeat_session/`.

**Limites de E1.** T3 est faussé par le test automatique de P5 (faux échec connu) : P5 passe sous O1 et O2. Seulement 15 prompts (intervalles larges, par exemple ×0,32 à ×0,69 pour O1 sur le Run 1). La qualité de P7 à P15 n'a pas été notée. Deux variantes de prompt seulement, écrites une fois, une exécution par condition. **E2 (contexte complet contre réduit) :** `[À COMPLÉTER : statut et résultat, niveau agents]`.

---

## 9. Discussion et enseignements

1. **Un petit échantillon trompe.** Sur les 20 premiers problèmes, le Run 1 semblait +10 points au-dessus de la base ; sur les 164 problèmes, la différence est de −1,2 point (p = 0,85). Un benchmark de 20 problèmes ne détecte que de très grands écarts.
2. **Format et capacité sont deux choses différentes.** Le critère « tests valides » du Run 3 était satisfait parce que le modèle suit mieux le format demandé, pas parce qu'il écrit de meilleurs tests. Évaluer avec un scoreur strict **et** un scoreur indulgent a fait apparaître l'écart. C'est aussi un point pratique pour l'assistant : l'agent de test doit accepter `unittest` et `pytest`.
3. **Décontaminer change la donne.** Plus de la moitié des exemples de tests d'OpenCodeInstruct recouvraient nos textes d'évaluation.
4. **L'efficacité dépend de la tâche.** Les réponses plus courtes du Run 1 valent pour les explications, les rapports de bugs et la revue de code, pas pour la complétion de code.
5. **Plus de tâches dans le mélange n'a pas aidé.** Le Run 3 perd significativement en correction, et réduire l'adaptateur ne règle pas le problème : la perte augmente régulièrement avec sa force.
6. **Écrire les critères avant évite de se raconter des histoires.** Chaque run a été accepté ou refusé selon une règle fixée avant de voir les résultats. Deux expériences (adaptateur réduit, benchmark corrigé) ont été définies après coup, et sont étiquetées comme exploratoires.
7. **La transparence sur les erreurs renforce les résultats.** Des erreurs du scoreur ont été trouvées en recoupant les résultats (section 14) ; les chiffres corrigés sont publiés avec les chiffres d'origine.

---


## 11. Sécurité et intégrité du pipeline

| Risque (section 3 du sujet) | Ce qui a été fait | Limite |
| --- | --- | --- |
| Fuite de secrets dans les données | Scan par expressions régulières et entropie (`data/secret_scan_report.json`). Résultat pour le Run 1 : aucune clé AWS, GitHub, Slack, Google, Stripe, de type OpenAI ni bloc de clé privée ; un JWT est l'exemple public de jwt.io ; 157 chaînes de type e-mail, dont 133 sur `example.com`. Pour le Run 3, 6 exemples retirés | Heuristique, peut manquer des secrets |
| Chaîne d'approvisionnement | Révisions des datasets et du modèle figées (`data/source_revisions.json`), empreinte SHA-256 de chaque adaptateur, format safetensors (pas de pickle) | On fait confiance au contenu des datasets publics |
| Code généré dangereux | L'entraînement n'exécute rien. L'évaluation exécute le code du modèle dans un sous-processus avec limite de temps, dans la machine temporaire de Kaggle | Pas un vrai bac à sable |
| Régression de sécurité après fine-tuning | Mesurée sur 39 prompts (section 8.5) | Jeux petits |
| Intégrité des résultats | Empreintes des données et des adaptateurs vérifiées dans chaque notebook, mutants figés, clés de notation séparées | |

---

## 12. Modèle retenu et intégration dans l'assistant

**Le Run 1 est le modèle fine-tuné de l'assistant** (fp16 ou nf4), avec le modèle de base disponible pour comparaison. Le chargement est fourni dans `serving/load_model.py`, avec les mêmes appels que les notebooks d'évaluation :

```python
from load_model import load_model, chat

model, tok = load_model("ft", precision="fp16", adapter_dir="chemin/vers/adapter_run1")   # ou kind="base"
print(chat(model, tok, "Write a Python function add(a, b) that returns a + b."))
```

Le module vérifie l'empreinte de l'adaptateur et refuse un autre fichier. Pour nf4, il fusionne d'abord l'adaptateur en fp16 puis quantize au chargement, comme dans la mesure. Si `peft` signale une version incompatible de `torchao`, il suffit de le désinstaller (`pip uninstall -y torchao`), il n'est pas utilisé.

L'adaptateur (environ 67 Mo) n'est pas versionné. Où le récupérer : `[À COMPLÉTER : lien de partage]`. Empreinte SHA-256 de `adapter_model.safetensors` : `02ec15117c3bb9e0e84b5a0a7eec98f0bf1d14f438d6fa592d56a3cbe90ab9f3`.

**Recommandation pour les agents.** Le modèle de base écrit des tests `unittest` : l'agent de génération de tests doit accepter `unittest` et `pytest`. Les réponses de sécurité du modèle doivent rester consultatives et être complétées par des outils d'analyse statique (bandit, semgrep).

---

## 13. Reproduire

| Étape | Action |
| --- | --- |
| 1 | `prepare_data.py` dans un notebook Kaggle **sans GPU** ; vérifier les deux empreintes (section 15) |
| 2 | `notebooks/train_run1.ipynb` sur un T4 (Internet activé) : installe `unsloth==2026.11.3 unsloth_zoo==2026.11.3 trl==1.15.0`, ré-exécute la préparation, vérifie les empreintes, entraîne |
| 3 | `notebooks/eval_finetuned.ipynb` : `VARIANT = "ft_bf16"` (adaptateur ajouté comme entrée Kaggle), puis `VARIANT = "base"` pour le contrôle |
| 4 | `notebooks/eval_quant_finetuned.ipynb` : fp16, INT8, nf4 |
| 5 | `notebooks/eval_humaneval164.ipynb`, `eval_security_extra.ipynb` |
| 6 | Run 2A : `train_run2a.ipynb` puis `eval_run2a.ipynb`. Run 3 : `prepare_data_run3.py`, `train_run3.ipynb`, `eval_run3.ipynb`, `eval_se_tasks.ipynb`, `eval_run3_scaled.ipynb` |
| 7 | Notation : feuilles aveugles, puis scripts de `tools/` (`unblind_and_score.py`, `unblind_quant.py`, `security_table.py`, `score_secextra.py`) |
| 8 | Re-notation du benchmark de tâches sans GPU : `python tools/rescore_se.py --results-dir results/run3/se_tasks --humaneval hf` |
| 9 | Figures : `python tools/make_figures.py --out figures` |

**Versions.** Entraînement : transformers 5.17.0 (rétrogradé par l'installation d'Unsloth). Évaluation : transformers 5.20.2, torch 2.11.0+cu130, peft 0.21.2, Python 3.13.16 ; `torchao` (version 0.10.0 préinstallée sur Kaggle) est désinstallé car incompatible avec peft 0.21.2 et inutilisé.

---


## 15. Licences, attributions et empreintes

**Modèle :** `Qwen/Qwen2.5-Coder-1.5B-Instruct` (licence : voir la fiche du modèle sur Hugging Face).

**Données (licences lues sur les pages des datasets ; à revérifier avant toute publication) :**
- `ise-uiuc/Magicoder-OSS-Instruct-75K` : MIT (données générées avec GPT-4)
- `nvidia/OpenCodeInstruct` : CC BY 4.0. **Attribution requise.**
- `bigcode/commitpackft` : MIT d'après la fiche, licence de chaque dépôt filtrée sur un ensemble permissif
- `CyberNative/Code_Vulnerability_Security_DPO` : Apache-2.0
- `Helmcode/stack-v3-devops` : ODC-By d'après la fiche. **Attribution requise.**
- `openai/openai_humaneval` : jeu d'évaluation

**Bibliothèques :** Unsloth, TRL, PEFT, bitsandbytes, Hugging Face Transformers et Datasets.

**Empreintes :**

| Objet | SHA-256 ou révision |
| --- | --- |
| `train.jsonl`, Run 1 | `8b2d6e743b8f8a23b89d20f1cc0f97d823a522134fe291e5aab0655dc7df2b2a` |
| `val.jsonl`, Run 1 | `01b59b3f8b4ad639993e20f566038d3942c3c55f291e5f4d4fbbff404e3cc116` |
| `train.jsonl`, Run 3 | `b2a8c933fed9a61eeb2dc1b5d8c06f0f1956d375f8a67fb8802624d7260b84f8` |
| `val.jsonl`, Run 3 | `20db6fddd0051a72716dd19b7777b08b9b05e9d23a3d41e227e08261eb75661f` |
| Adaptateur Run 1 | `02ec15117c3bb9e0e84b5a0a7eec98f0bf1d14f438d6fa592d56a3cbe90ab9f3` |
| Adaptateur Run 2A | `c047a5b40fc42fedac6fbff16b365e69a366536db76d16382319fac0b7917f92` |
| Adaptateur Run 3 | `5e945e408e60edf3ded0b4a5d31b3791f6f14bc46e6432e99519ac6a16e889ca` |
| Jeu de mutants | `4ab436bdae2b7493e7c898cc3e0a1164dea2d7c9653628f1a3becf045ab33f0e` |
| Dataset Magicoder (révision) | `5f839b1f368a76b161028bb9edff055db34022b2` |
| HumanEval (révision) | `7dce6050a7d6d172f3cc5c32aa97f52fa1a2e544` |
| Modèle Qwen2.5-Coder-1.5B-Instruct (révision) | `2e1fd397ee46e1388853d2af2c993145b0f1098a` |
