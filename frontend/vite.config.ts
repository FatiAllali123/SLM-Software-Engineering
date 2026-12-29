import type { IncomingMessage } from 'node:http'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv, type ProxyOptions } from 'vite'

// En développement, le navigateur appelle uniquement l'origine du serveur Vite
// (voir src/config.ts) : ce proxy relaie les routes de l'API vers le backend
// côté serveur, ce qui évite toute requête cross-origin (donc tout CORS)
// pendant `npm run dev`, quelle que soit la configuration CORS du backend.
//
// `bypass` restreint le proxy aux requêtes POST : la route "/devops" existe à
// la fois côté API (POST) et côté page React (GET, via /devops) ; sans ce
// garde-fou, la navigation vers l'écran DevOps serait elle-même proxyée vers
// le backend au lieu d'être servie par Vite.
function apiProxy(target: string, apiKey?: string): ProxyOptions {
  return {
    target,
    changeOrigin: true,
    // La clé d'API (variable API_KEY du fichier .env, SANS préfixe VITE_) est ajoutée ici, côté serveur
    // de développement : elle n'est jamais incluse dans le code envoyé au navigateur.
    headers: apiKey ? { 'X-API-Key': apiKey } : undefined,
    bypass: (req: IncomingMessage) => (req.method === 'POST' ? undefined : req.url),
  }
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const apiTarget = env.VITE_API_URL || 'http://localhost:8000'
  const apiKey = env.API_KEY || undefined

  return {
    plugins: [react()],
    server: {
      proxy: {
        '/analyze': apiProxy(apiTarget, apiKey),
        '/generate-tests': apiProxy(apiTarget, apiKey),
        '/review': apiProxy(apiTarget, apiKey),
        '/devops': apiProxy(apiTarget, apiKey),
        '/execute': apiProxy(apiTarget, apiKey),
        '/approvals': apiProxy(apiTarget, apiKey),
        // GET /monitoring/summary : pas de page React portant ce chemin (la page est /supervision), donc aucun
        // contournement : toutes les méthodes sont relayées vers le backend.
        '/monitoring': { ...apiProxy(apiTarget, apiKey), bypass: undefined },
        '/health': { target: apiTarget, changeOrigin: true },
      },
    },
  }
})
