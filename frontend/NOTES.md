# Notes de conception du frontend

Ce document explique les choix techniques importants de l'interface. L'installation et les écrans sont décrits
dans le [README](README.md), le format des échanges dans le [contrat d'API](../docs/api_contract.md).

## Communication avec le backend

- **Relais en développement.** Avec `npm run dev`, le navigateur n'appelle que le serveur Vite, qui transmet les
  requêtes au backend (voir `vite.config.ts`). Cela évite les blocages CORS et garde la clé d'API hors du
  navigateur.
- **Cas particulier de `/devops`.** Cette adresse est à la fois une page de l'interface (`GET`) et une route de
  l'API (`POST`). Le relais ne transmet donc que les requêtes `POST` sur les routes de tâches. La supervision et
  `/health`, qui n'ont pas de page à la même adresse, sont relayées sans cette restriction.

## Gestion des erreurs

- **Aucune erreur silencieuse.** Si le backend est arrêté ou si sa réponse est illisible, `src/api/client.ts`
  renvoie une erreur `NETWORK_ERROR` que l'interface affiche normalement.
- **Réponses DevOps incomplètes.** Si un champ manque (verdict, liste de contrôle, actions), l'écran affiche un
  message de remplacement au lieu de planter.

## Validation humaine

- **Exécution après accord.** Approuver des tests générés les exécute dans le bac à sable. Pour l'analyse, la
  revue et DevOps, approuver confirme seulement que l'avertissement a été lu.
- **Décision vérifiée.** L'interface n'affiche « approuvé » ou « refusé » que si le backend a accepté la
  décision. Si la demande a expiré ou a déjà été traitée, l'erreur est affichée.

## Données affichées

- **Supervision agrégée.** L'écran montre des totaux et des mesures techniques. Les lignes du journal d'audit ne
  sont pas consultables une par une, par choix de sécurité.
- **Rien n'est enregistré dans le navigateur.** L'historique et les résultats restent en mémoire et disparaissent
  au rechargement de la page.
- **Graphiques sans bibliothèque.** Ils sont dessinés directement en SVG, ce qui évite une dépendance de plus.
