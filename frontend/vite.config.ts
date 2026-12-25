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
function apiProxy(target: string): ProxyOptions {
  return {
    target,
    changeOrigin: true,
    bypass: (req: IncomingMessage) => (req.method === 'POST' ? undefined : req.url),
  }
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const apiTarget = env.VITE_API_URL || 'http://localhost:8000'

  return {
    plugins: [react()],
    server: {
      proxy: {
        '/analyze': apiProxy(apiTarget),
        '/generate-tests': apiProxy(apiTarget),
        '/review': apiProxy(apiTarget),
        '/devops': apiProxy(apiTarget),
        '/execute': apiProxy(apiTarget),
        '/approvals': apiProxy(apiTarget),
        '/health': { target: apiTarget, changeOrigin: true },
      },
    },
  }
})
