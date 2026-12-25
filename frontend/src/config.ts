const rawApiUrl = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

// En développement (`npm run dev`), on appelle une URL relative : le proxy défini
// dans vite.config.ts relaie vers le backend côté serveur, donc le navigateur ne
// voit qu'une seule origine et aucune requête cross-origin (CORS) n'est émise.
// En production, il n'y a pas de serveur de développement : on appelle directement
// VITE_API_URL (le backend doit alors autoriser l'origine du frontend en CORS).
export const API_URL = import.meta.env.DEV ? '' : rawApiUrl.replace(/\/+$/, '')

export const IS_DEMO = import.meta.env.VITE_DEMO === 'true'

export const MAX_CODE_BYTES = 50 * 1024
