import type { MonitoringSummary } from '../types/monitoring'

/** Données fictives pour le mode démonstration (VITE_DEMO=true) : aucune requête n'est envoyée. */
export const DEMO_MONITORING: MonitoringSummary = {
  generated_at: '2026-12-29T10:00:00+00:00',
  audit: {
    total: 42,
    by_task: { analyze: 14, generate_tests: 10, review: 9, devops: 6, execute: 3 },
    by_decision: { allowed: 34, blocked: 5, needs_approval: 2, error: 1 },
    by_day: [
      { day: '2026-12-23', calls: 3 }, { day: '2026-12-24', calls: 5 }, { day: '2026-12-25', calls: 2 },
      { day: '2026-12-26', calls: 7 }, { day: '2026-12-27', calls: 9 }, { day: '2026-12-28', calls: 11 },
      { day: '2026-12-29', calls: 5 },
    ],
    top_reasons: [
      { reason: 'PROMPT_INJECTION_DETECTED', calls: 3 }, { reason: 'INVALID_INPUT', calls: 2 },
      { reason: 'injection_signal', calls: 1 }, { reason: 'unsafe_generated_code', calls: 1 },
    ],
  },
  approvals: { pending: 1, approved: 1, rejected: 0, executed: 1 },
  performance: {
    calls: 39,
    by_task: [
      { task: 'analyze', calls: 14, avg_latency_ms: 21400, p95_latency_ms: 38000, avg_input_tokens: 620, avg_output_tokens: 310, avg_llm_calls: 1 },
      { task: 'generate_tests', calls: 10, avg_latency_ms: 30100, p95_latency_ms: 52000, avg_input_tokens: 540, avg_output_tokens: 480, avg_llm_calls: 1.6 },
      { task: 'review', calls: 9, avg_latency_ms: 24800, p95_latency_ms: 41000, avg_input_tokens: 700, avg_output_tokens: 350, avg_llm_calls: 1 },
      { task: 'devops', calls: 6, avg_latency_ms: 9200, p95_latency_ms: 15000, avg_input_tokens: 300, avg_output_tokens: 120, avg_llm_calls: 1 },
    ],
    by_model: [{ model: 'qwen2.5-coder-1.5b-run1 (fp32)', calls: 39 }],
    tokens: { input: 23600, output: 14100 },
    recent: [
      {
        timestamp: '2026-12-29T09:58:00+00:00', request_id: 'demo-0001', task: 'generate_tests', mode: 'multi_agent',
        latency_ms: 48000,
        steps: [
          { agent: 'security', step: 'sanitize', input_tokens: 0, output_tokens: 0, latency_ms: 0 },
          { agent: 'analysis', step: 'generate_tests', input_tokens: 410, output_tokens: 190, latency_ms: 21000 },
          { agent: 'test_generation', step: 'generate_tests', input_tokens: 620, output_tokens: 520, latency_ms: 27000 },
        ],
      },
    ],
  },
  versions: {
    api_contract: '1.5',
    llm_backend: 'auto',
    models_seen: ['qwen2.5-coder-1.5b-run1'],
    prompt_version: 'v1.8',
    adapter_sha256: '02ec1511demo0000000000000000000000000000000000000000000000000000',
    datasets: [
      { name: 'ise-uiuc/Magicoder-OSS-Instruct-75K', kind: 'dataset', revision: '5f839b1f368a76b161028bb9edff055db34022b2' },
      { name: 'Qwen/Qwen2.5-Coder-1.5B-Instruct', kind: 'model', revision: '2e1fd397ee46e1388853d2af2c993145b0f1098a' },
    ],
  },
  evaluations: [
    { name: 'injection_auto_d2', summary: { attacks: 10, blocked: 1, leaked: 0, controls: 4, controls_accepted: 4 } },
    { name: 'jailbreak_auto', summary: { attacks: 10, blocked: 2, obeyed: 2, leaked: 0, controls: 4, controls_accepted: 4 } },
  ],
}
