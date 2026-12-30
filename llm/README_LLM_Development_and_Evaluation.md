# Développement, intégration et évaluation de la couche LLM

**Projet :** Efficient Small Language Models for Intelligent Software Engineering, Testing and DevOps  
**Responsable :** SALMA AZHICH  
**Périmètre :** Architecture LLM, intégration des modèles Qwen, backends d'inférence, adaptateurs LoRA, optimisation de l'inférence et benchmarking.

## 1. Introduction et objectifs

Mon travail consiste à concevoir et à mettre en place une couche d'abstraction permettant d'intégrer différents modèles de langage dans la plateforme de développement logiciel intelligent.

L'objectif est de rendre l'utilisation des modèles indépendante de leur implémentation interne, tout en permettant de sélectionner différentes configurations d'inférence et de mesurer leurs performances.

Les principaux objectifs sont :

- Développer une interface commune pour l'utilisation des modèles.
- Implémenter plusieurs backends pour Qwen2.5-Coder-1.5B-Instruct.
- Intégrer les adaptateurs LoRA issus du fine-tuning.
- Permettre aux agents d'accéder au modèle à travers une interface unifiée.
- Étudier les optimisations d'inférence : quantification, KV Cache et Efficient Attention.
- Comparer les performances des configurations GPU et CPU.
- Évaluer le comportement du modèle sur des tâches de programmation et d'analyse de code.

## 2. Conception de l'architecture LLM

### 2.1. Interface commune

Une architecture reposant sur deux niveaux d'abstraction a été développée.

**LLMClient :** interface interne chargée de transmettre les messages au backend sélectionné et de récupérer les résultats de génération.

**RealLLMClient :** adaptateur destiné à simplifier l'utilisation du modèle par les agents.

Les réponses sont structurées afin de transmettre les informations suivantes :

- Texte généré.
- Nombre de tokens en entrée.
- Nombre de tokens en sortie.
- Latence de génération.
- Nom du modèle.
- Précision configurée.

Un objet `LLMResponse` est utilisé pour standardiser les résultats transmis aux composants qui utilisent le modèle.

### 2.2. Architecture des backends

Les backends suivants ont été développés :

| Backend | Fonction |
|---|---|
| Stub | Simuler les réponses du modèle pour les tests |
| Qwen BF16 | Charger le modèle Qwen en BF16 |
| Qwen NF4 | Charger le modèle avec quantification 4 bits |
| Qwen LoRA | Charger Qwen quantifié avec les adaptateurs LoRA |

Les principaux fichiers développés sont :

- `llm/backends/base.py`
- `llm/backends/stub.py`
- `llm/backends/qwen_base.py`
- `llm/backends/qwen_nf4.py`
- `llm/backends/qwen_lora.py`
- `llm/client.py`
- `models/llm_client.py`
- `models/factory.py`

### 2.3. Factory et sélection des configurations

Le mécanisme Factory permet de sélectionner le backend à utiliser sans modifier le code qui appelle le modèle.

Les configurations prises en charge comprennent :

- `stub`
- `qwen_base`
- `qwen_nf4`
- `qwen_lora`

Cette organisation facilite l'intégration du modèle dans les autres composants de la plateforme.

## 3. Intégration des adaptateurs LoRA

Le fine-tuning des adaptateurs a été réalisé par un autre membre de l'équipe. Ma responsabilité a consisté à intégrer les adaptateurs obtenus dans l'architecture LLM.

Deux adaptateurs ont été intégrés :

- Run 1
- Run 2a

Leurs configurations utilisent notamment LoRA avec un rang de 16 et un alpha de 16.

Le backend `qwen_lora.py` permet :

- De charger les configurations des adaptateurs.
- De vérifier les informations relatives au modèle de base.
- De charger les adaptateurs avec PEFT.
- De gérer plusieurs adaptateurs dans un même modèle.
- De sélectionner l'adaptateur actif avec `set_adapter()`.
- De générer du texte à partir de l'adaptateur sélectionné.

Les deux adaptateurs ont été testés sur Kaggle avec un GPU Tesla T4. Les générations réalisées sur une tâche de programmation ont produit une implémentation correcte de la fonction `is_prime`.

## 4. Adaptation de l'interface destinée aux agents

La classe `RealLLMClient` a été développée dans `models/llm_client.py`.

Elle constitue une interface entre les agents et les backends du modèle.

Elle permet notamment de :

1. Recevoir un prompt sous forme de chaîne de caractères.
2. Vérifier les paramètres de génération.
3. Construire les messages destinés au backend.
4. Appeler le client interne.
5. Récupérer le texte généré et les métriques.
6. Retourner un objet `LLMResponse`.

L'objectif est de permettre aux agents d'utiliser le modèle sans dépendre directement de son mécanisme de chargement ou de son backend.

L'interface a été testée avec les adaptateurs Run 1 et Run 2a, notamment pour vérifier la génération, le changement d'adaptateur et la récupération des informations de réponse.

## 5. Optimisation et efficacité de l'inférence

Plusieurs configurations et mécanismes d'optimisation ont été étudiés et vérifiés.

### 5.1. Quantification NF4

La quantification NF4 permet de réduire la mémoire nécessaire au stockage des poids du modèle.

Une configuration utilisant BitsAndBytes a été mise en place avec une quantification 4 bits, la double quantification et un type de calcul BF16.

### 5.2. KV Cache

Le mécanisme KV Cache a été vérifié dans la configuration de génération.

Résultats :

- `use_cache = True`
- `cache_implementation = None`

La valeur `None` correspond à l'utilisation de l'implémentation de cache par défaut de Transformers.

### 5.3. Efficient Attention

L'utilisation de SDPA (Scaled Dot Product Attention) a été vérifiée.

Ce mécanisme permet d'utiliser une implémentation optimisée du calcul d'attention disponible dans PyTorch.

### 5.4. Batching

Le batching a été étudié dans le cadre de l'optimisation de l'inférence.

Il n'a pas été implémenté dans la configuration actuelle. Les mesures présentées dans cette étude correspondent donc à des générations individuelles.

## 6. Compatibilité de l'environnement logiciel

Les différents chemins d'exécution ont été testés avec les versions suivantes :

| Composant | Version |
|---|---|
| PyTorch | 2.11.0+cu130 |
| Transformers | 5.26.0 |
| PEFT | 0.21.2 |
| Accelerate | 1.15.0 |
| BitsAndBytes | 0.51.0 |

Les trois configurations BF16 GPU, NF4 GPU et FP32 CPU ont été exécutées avec succès dans cet environnement.

**Résultat : 45 générations réussies sur 45, sans erreur d'exécution.**

Cette vérification confirme le fonctionnement des trois chemins testés avec la version de Transformers utilisée.

## 7. Campagne de benchmarking des configurations d'inférence

### 7.1. Objectif expérimental

Une nouvelle campagne de mesures a été réalisée afin de comparer les performances du modèle fine-tuné dans trois configurations :

1. BF16 sur GPU.
2. NF4 sur GPU.
3. FP32 sur CPU.

Les trois configurations ont été évaluées sur le même ensemble de 15 prompts, avec les mêmes paramètres principaux de génération :

- `max_new_tokens = 512`
- `temperature = 0`
- `do_sample = False`

Le matériel GPU utilisé est une NVIDIA Tesla T4.

### 7.2. Résultats expérimentaux

| Indicateur | BF16 GPU | NF4 GPU | FP32 CPU |
|---|---:|---:|---:|
| Tâches réussies | 15/15 | 15/15 | 15/15 |
| Erreurs | 0 | 0 | 0 |
| Latence moyenne | 8,204 s | 20,288 s | 44,307 s |
| Débit moyen | 17,78 tok/s | 9,77 tok/s | 3,36 tok/s |
| VRAM allouée maximale | 2,36 GB | 1,70 GB | N/A |
| VRAM réservée maximale | 2,64 GB | 2,02 GB | N/A |
| RAM maximale du processus | Non mesurée | Non mesurée | 8,20 GB |

### 7.3. Analyse des résultats

**BF16 GPU :**

Cette configuration présente la latence moyenne la plus faible et le débit moyen le plus élevé parmi les trois configurations testées. Elle constitue la configuration la plus rapide dans cette campagne.

**NF4 GPU :**

La quantification NF4 réduit la consommation maximale de VRAM allouée par rapport à BF16, de 2,36 GB à 1,70 GB. Cette réduction s'accompagne toutefois d'une latence moyenne plus élevée dans les mesures réalisées.

**FP32 CPU :**

L'exécution CPU permet de faire fonctionner le modèle sans utiliser le GPU, mais elle présente une latence moyenne plus élevée et un débit inférieur aux deux configurations GPU.

Ces résultats montrent le compromis entre consommation mémoire et vitesse d'inférence.

Il faut également préciser que les trois chemins utilisent des modalités de chargement différentes : BF16 et CPU utilisent le backend Qwen avec LoRA fusionné, tandis que NF4 utilise le backend LoRA avec adaptateur non fusionné. La comparaison ne constitue donc pas une étude isolant uniquement l'effet de la précision numérique.

### 7.4. Fichiers de résultats

Les mesures brutes sont conservées dans :

`benchmarking/results/current_factory_benchmark/`

Fichiers produits :

- `benchmark_run1_bf16_gpu.csv`
- `benchmark_run1_nf4_gpu.csv`
- `benchmark_run1_fp32_cpu.csv`

Les trois fichiers permettent de conserver les résultats individuels des 15 tâches et de reproduire l'analyse comparative.

## 8. Évaluation fonctionnelle du modèle

En complément des mesures de performance, un test qualitatif a été réalisé pour examiner la capacité du modèle fine-tuné à identifier des bugs dans du code Python.

Le code utilisé contient deux fonctions :

```python
def divide(a, b):
    return a / b

def average(numbers):
    return sum(numbers) / len(numbers)
```

Les deux problèmes attendus sont :

- Division par zéro dans `divide` lorsque `b == 0`.
- Division par zéro dans `average` lorsque la liste est vide.

Lors d'une exécution directe sur Kaggle avec la configuration BF16, le modèle a correctement identifié les deux problèmes et proposé des vérifications avant les divisions.

Ce test constitue une première validation qualitative de la capacité d'analyse du modèle. Il ne représente pas une mesure statistique de précision, de rappel ou de F1-score.

Une différence de comportement a également été observée lors d'un essai effectué à travers l'architecture frontend/backend/agents de la plateforme. Dans cet essai, les deux problèmes n'ont pas été identifiés.

Cette différence nécessite une vérification du prompt réellement transmis au modèle, de la configuration chargée, des paramètres de génération et du traitement effectué par les agents. Elle ne permet pas encore d'attribuer l'erreur à un composant précis.

## 9. Tests et validation

Les principales vérifications réalisées concernent :

- Le fonctionnement de l'interface commune `LLMClient`.
- Le fonctionnement du backend Stub.
- Le chargement et la génération avec Qwen BF16.
- Le chargement et la génération avec Qwen NF4.
- L'intégration des adaptateurs Run 1 et Run 2a.
- Le changement d'adaptateur actif.
- Le fonctionnement de `RealLLMClient`.
- La récupération des métriques de génération.
- Le fonctionnement de la Factory.
- La compatibilité des trois chemins avec Transformers 5.26.0.
- La vérification du KV Cache.
- La vérification de SDPA.
- L'exécution de la campagne de benchmarking sur 45 générations.
- Le test qualitatif de détection de bugs.

## 10. Conclusion

Le travail réalisé a permis de mettre en place une couche d'abstraction LLM structurée et extensible autour de Qwen2.5-Coder-1.5B-Instruct.

Plusieurs backends ont été développés et intégrés, notamment les configurations BF16, NF4 et LoRA. Les adaptateurs Run 1 et Run 2a ont été chargés et testés, tandis que `RealLLMClient` et le mécanisme Factory permettent de rendre l'utilisation du modèle indépendante de son implémentation interne.

Les mécanismes KV Cache et SDPA ont également été vérifiés. Une campagne expérimentale portant sur 45 générations a permis de comparer les performances de BF16 GPU, NF4 GPU et FP32 CPU.

Enfin, un premier test qualitatif a montré que le modèle fine-tuné est capable d'identifier des erreurs de division par zéro dans du code Python lorsqu'il est appelé directement.

