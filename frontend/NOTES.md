# Notes de conception

Écarts assumés entre les maquettes (`Maquettes_en_png/`) et ce qui est construit, et
limites de l'API (`api_contract.md`, v1.2).

## Fonctionnalités des maquettes non implémentées (aucune route API ne les fournit)

- **Comparaison « Base / Run 1 » et fine-tuning.** Les maquettes affichent une bascule
  de modèle et des écarts de performance (HumanEval, p-value, etc.). Le contrat n'expose
  aucune route de ce type (`get_llm_client` est interne au backend). Retiré de l'interface.
- ~~**Historique persistant et graphiques (tokens, latence dans le temps).**~~ **Fait le 29/12 :**
  la route `GET /monitoring/summary` (contrat v1.6) et l'onglet *Supervision* affichent des
  graphiques (appels par tâche, décisions, jours, raisons de refus, validations), les latences
  et jetons par tâche, les trajectoires des agents, les versions et les résultats d'attaques.
  Les graphiques sont des SVG sans bibliothèque. L'activité en mémoire du *Tableau de bord* reste.
- ~~**Journal d'audit consultable.**~~ **Fait le 29/12**, sous forme d'agrégats seulement : on
  ne peut pas lire les lignes du journal une à une depuis l'interface (choix de sécurité).
- **Coût estimé en $.** Non fourni par l'API (seulement `input_tokens`, `output_tokens`,
  `latency_ms`, `model`, `precision`). Retiré des statistiques affichées.
- **Approbation « Écriture dans le dépôt ».** La maquette B3 montre une validation pour
  une modification de fichier (`git write`). Ce n'est pas une action du contrat : les
  seules raisons d'approbation sont `injection_signal`, `suspicious_output` et
  `devops_blocking`, et aucune porte n'écrit dans un dépôt. Remplacé par les vraies
  raisons, affichées en français avec leur explication.

## Comportements de l'API pris en compte

- Le mode stub du backend (`LLM_BACKEND=stub`) ne produit jamais de réponse `202
  needs_approval` : ce flux n'est démontrable qu'en mode démonstration
  (`VITE_DEMO=true`) tant que le vrai filtre de sécurité n'est pas branché.
- Seule l'approbation de `generate_tests` déclenche une exécution réelle dans le bac à
  sable (le résultat contient alors `execution`). Pour `analyze`, `review` et `devops`,
  approuver acquitte simplement l'avertissement : rien ne s'exécute.
- Les réponses `/devops` sont traitées de façon tolérante : `deployment_readiness`,
  `checklist`, `next_steps`, `verdict` peuvent être absents ou avoir une valeur
  inconnue (mode stub) ; l'interface affiche un message de repli plutôt que de planter.
- Le backend n'accepte que `language: "python"` (sauf `/devops`, qui impose
  `"devops"`) : les autres valeurs renvoient `UNSUPPORTED_LANGUAGE` ou `INVALID_INPUT`,
  affichés tels quels.

## Robustesse face au vrai backend (corrections)

- `src/api/client.ts` ne lève plus jamais d'exception : un échec réseau ou CORS se
  traduit par une enveloppe `{status: "error", error: {code: "NETWORK_ERROR", ...}}`
  affichée normalement via `ErrorBanner`. Avant cette correction, une requête bloquée
  par CORS ou un backend injoignable plantait silencieusement l'appel (rejet de promesse
  non récupéré) sans aucun message à l'écran.
- La décision d'approbation (`POST /approvals/{id}`) vérifie désormais `error` dans la
  réponse avant de marquer la tâche comme approuvée/refusée (cas `APPROVAL_NOT_FOUND`,
  `APPROVAL_ALREADY_DECIDED`, ou un double-clic concurrent) ; l'erreur s'affiche au lieu
  d'être ignorée.
- **CORS en développement** : `npm run dev` passe par un proxy Vite (voir
  `vite.config.ts`) pour éviter toute requête cross-origin depuis le navigateur — voir
  le README. Le proxy ne relaie que les requêtes `POST` sur les chemins d'API, pour ne
  pas intercepter la navigation vers la page `/devops` (collision de chemin avec la
  porte `POST /devops`).

## État au moment de la livraison

L'interface a été vérifiée :
- en mode démonstration (`VITE_DEMO=true`), écran par écran, y compris les flux
  d'approbation (202) pour les 5 types de tâche, par navigateur headless automatisé ;
- par relecture attentive de `api_contract.md` pour le format des requêtes/réponses ;
- `npm run build`, `npm run lint` et `npm run test` passent.

Le backend tourne maintenant en local (mode stub) mais n'est pas accessible depuis
l'environnement où ce frontend a été développé (sandbox sans accès au réseau de la
machine de l'utilisateur) : la vérification contre le vrai backend doit être faite dans
le navigateur par l'utilisateur. Le mode stub ne produit jamais de `202
needs_approval` ; ce flux reste donc à valider avec un backend `LLM_BACKEND=auto` ou
une fois le filtre de sécurité branché.
