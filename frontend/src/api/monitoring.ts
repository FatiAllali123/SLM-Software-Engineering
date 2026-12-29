import { API_URL } from '../config'
import { networkError } from './errors'
import type { ApiError } from '../types/api'
import type { MonitoringSummary } from '../types/monitoring'

export type MonitoringResult = { data: MonitoringSummary } | { error: ApiError }

const FROM_STATUS: Record<number, string> = { 401: 'UNAUTHORIZED', 429: 'RATE_LIMITED' }

/** Lit la supervision. Les erreurs sont réduites à un code connu : jamais de texte brut du serveur. */
export async function fetchMonitoring(): Promise<MonitoringResult> {
  let response: Response
  try {
    response = await fetch(`${API_URL}/monitoring/summary`)
  } catch {
    return { error: networkError() }
  }
  if (!response.ok) {
    const code = FROM_STATUS[response.status] ?? 'INTERNAL_ERROR'
    return { error: { code, message: `Réponse inattendue du serveur (HTTP ${response.status}).` } }
  }
  try {
    const data = (await response.json()) as MonitoringSummary
    if (!data || typeof data !== 'object' || !data.audit || !data.performance || !data.versions) {
      return { error: { code: 'INTERNAL_ERROR', message: 'Réponse de supervision invalide.' } }
    }
    return { data }
  } catch {
    return { error: networkError('La réponse du serveur est illisible (pas un JSON valide).') }
  }
}
