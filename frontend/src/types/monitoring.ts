export interface MonitoringSummary {
  generated_at: string
  audit: {
    total: number
    by_task: Record<string, number>
    by_decision: Record<string, number>
    by_day: { day: string; calls: number }[]
    top_reasons: { reason: string; calls: number }[]
  }
  approvals: Record<string, number>
  performance: {
    calls: number
    by_task: {
      task: string
      calls: number
      avg_latency_ms: number
      p95_latency_ms: number
      avg_input_tokens: number
      avg_output_tokens: number
      avg_llm_calls: number
    }[]
    by_model: { model: string; calls: number }[]
    tokens: { input: number; output: number }
    recent: {
      timestamp: string
      request_id: string
      task: string
      mode: string
      latency_ms: number
      steps: { agent: string; step: string; input_tokens: number; output_tokens: number; latency_ms: number }[]
    }[]
  }
  versions: {
    api_contract: string
    llm_backend: string
    models_seen: string[]
    prompt_version: string | null
    adapter_sha256: string | null
    datasets: { name: string; kind: string; revision: string }[]
  }
  evaluations: { name: string; summary: Record<string, number> }[]
}
