import { API_URL } from '../config'
import { networkError } from './errors'
import type {
  AnalyzeResult,
  CodeTaskRequest,
  DevOpsRequest,
  DevOpsResult,
  Envelope,
  ExecuteRequest,
  ExecuteResult,
  ReviewResult,
  TaskName,
  TestsResult,
} from '../types/api'

function errorEnvelope<T>(task: TaskName, code: string, message: string): Envelope<T> {
  return {
    request_id: '',
    status: ['PROMPT_INJECTION_DETECTED', 'UNAUTHORIZED', 'RATE_LIMITED'].includes(code) ? 'blocked' : 'error',
    task,
    result: null,
    metrics: null,
    error: { code, message },
  }
}

function extractDetailMessage(detail: unknown): string | undefined {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (item && typeof item === 'object' && 'msg' in item ? String((item as { msg: unknown }).msg) : null))
      .filter((m): m is string => !!m)
    return messages.length > 0 ? messages.join(' ; ') : undefined
  }
  return undefined
}

async function parseEnvelope<T>(response: Response, task: TaskName): Promise<Envelope<T>> {
  let text: string
  try {
    text = await response.text()
  } catch {
    return errorEnvelope<T>(task, 'NETWORK_ERROR', networkError().message)
  }

  let parsed: unknown
  try {
    parsed = text ? JSON.parse(text) : null
  } catch {
    return errorEnvelope<T>(task, 'NETWORK_ERROR', 'La réponse du serveur est illisible (pas un JSON valide).')
  }

  if (parsed && typeof parsed === 'object' && 'request_id' in parsed && 'status' in parsed) {
    return parsed as Envelope<T>
  }

  // Réponse hors enveloppe (ex. erreur FastAPI par défaut : {"detail": "..."} ou {"detail": [...]})
  const detail =
    parsed && typeof parsed === 'object' && 'detail' in parsed
      ? extractDetailMessage((parsed as { detail: unknown }).detail)
      : undefined

  const FROM_STATUS: Record<number, string> = {
    401: 'UNAUTHORIZED',
    404: 'APPROVAL_NOT_FOUND',
    409: 'APPROVAL_ALREADY_DECIDED',
    410: 'APPROVAL_EXPIRED',
    429: 'RATE_LIMITED',
  }
  const code =
    FROM_STATUS[response.status] ??
    (response.status >= 400 && response.status < 500 ? 'INVALID_INPUT' : 'INTERNAL_ERROR')

  return errorEnvelope<T>(task, code, detail ?? `Réponse inattendue du serveur (HTTP ${response.status}).`)
}

async function post<T>(path: string, body: unknown, task: TaskName): Promise<Envelope<T>> {
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  } catch {
    // Échec réseau (serveur injoignable) ou requête bloquée par la politique CORS du navigateur.
    return errorEnvelope<T>(task, 'NETWORK_ERROR', networkError().message)
  }
  return parseEnvelope<T>(response, task)
}

export function analyze(req: CodeTaskRequest): Promise<Envelope<AnalyzeResult>> {
  return post<AnalyzeResult>('/analyze', req, 'analyze')
}

export function generateTests(req: CodeTaskRequest): Promise<Envelope<TestsResult>> {
  return post<TestsResult>('/generate-tests', req, 'generate_tests')
}

export function review(req: CodeTaskRequest): Promise<Envelope<ReviewResult>> {
  return post<ReviewResult>('/review', req, 'review')
}

export function runDevOps(req: DevOpsRequest): Promise<Envelope<DevOpsResult>> {
  return post<DevOpsResult>('/devops', { ...req, language: 'devops' }, 'devops')
}

export function execute(req: ExecuteRequest): Promise<Envelope<ExecuteResult>> {
  return post<ExecuteResult>('/execute', req, 'execute')
}

export function decideApproval(decisionUrl: string, approved: boolean, task: TaskName): Promise<Envelope<unknown>> {
  return post<unknown>(decisionUrl, { approved }, task)
}
