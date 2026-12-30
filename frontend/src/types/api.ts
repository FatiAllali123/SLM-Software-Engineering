export type TaskName = 'analyze' | 'generate_tests' | 'review' | 'execute' | 'devops'

export type Mode = 'single_agent' | 'multi_agent'

export type EnvelopeStatus = 'ok' | 'error' | 'blocked' | 'needs_approval'

export type Severity = 'low' | 'medium' | 'high' | string

export type IssueCategory = 'bug' | 'vulnerability' | 'quality' | 'style' | string

export type ReviewVerdict = 'approve' | 'approve_with_comments' | 'request_changes' | string

export type ApprovalState = 'pending' | 'approved' | 'rejected' | 'executed'

export type ApprovalReason = 'injection_signal' | 'suspicious_output' | 'devops_blocking' | string

export type KnownErrorCode =
  | 'INVALID_INPUT'
  | 'UNSUPPORTED_LANGUAGE'
  | 'CODE_TOO_LARGE'
  | 'TOOL_NOT_ALLOWED'
  | 'PROMPT_INJECTION_DETECTED'
  | 'SANDBOX_ERROR'
  | 'MODEL_ERROR'
  | 'INTERNAL_ERROR'
  | 'UNAUTHORIZED'
  | 'RATE_LIMITED'
  | 'APPROVAL_EXPIRED'
  | 'APPROVAL_NOT_FOUND'
  | 'APPROVAL_ALREADY_DECIDED'
  // Code local, jamais renvoyé par l'API : utilisé quand le backend est injoignable.
  | 'NETWORK_ERROR'

export interface ApiError {
  code: KnownErrorCode | string
  message: string
}

export interface Metrics {
  model?: string
  precision?: string
  input_tokens?: number
  output_tokens?: number
  latency_ms?: number
  llm_calls?: number
  mode?: Mode | string
}

export interface Approval {
  state: ApprovalState
  reasons: ApprovalReason[]
  decision_url: string
}

export interface Envelope<T> {
  request_id: string
  status: EnvelopeStatus
  task: TaskName
  result: T | null
  metrics: Metrics | null
  error: ApiError | null
  approval?: Approval
}

export interface Issue {
  line: number | null
  severity: Severity
  category: IssueCategory
  message: string
}

export interface AnalyzeResult {
  issues: Issue[]
  summary: string
}

export interface ExecuteResult {
  stdout: string
  stderr: string
  exit_code: number
  timed_out: boolean
  duration_ms: number
}

export interface TestsResult {
  tests: string
  test_count: number
  summary: string
  execution?: ExecuteResult
}

export interface Finding {
  line: number | null
  severity: Severity
  message: string
}

export interface ReviewResult {
  findings: Finding[]
  verdict: ReviewVerdict
  summary: string
}

export interface DevOpsFinding {
  line?: number | null
  severity?: string
  category?: string
  rule?: string
  message?: string
  recommendation?: string
}

export interface ChecklistItem {
  item?: string
  status?: string
  rules?: string[]
}

export interface NextStep {
  rule?: string
  severity?: string
  occurrences?: number
  action?: string
}

export interface DeploymentReadiness {
  ready?: boolean
  reason?: string
  checklist?: ChecklistItem[]
  next_steps?: NextStep[]
}

export interface DevOpsResult {
  kind?: string
  verdict?: string
  findings?: DevOpsFinding[]
  deployment_readiness?: DeploymentReadiness
  summary?: string
  stats?: Record<string, unknown>
}

export interface DecisionResult {
  decision?: 'approved' | 'rejected'
  state?: ApprovalState
  execution?: ExecuteResult
  [key: string]: unknown
}

export type AnyResult = AnalyzeResult | TestsResult | ReviewResult | DevOpsResult | ExecuteResult

export interface CodeTaskRequest {
  code: string
  language?: string
  mode?: Mode
}

export interface ExecuteRequest {
  code: string
  language?: string
  timeout_s?: number
}

export interface DevOpsRequest {
  code: string
  language?: 'devops'
  mode?: Mode
}
