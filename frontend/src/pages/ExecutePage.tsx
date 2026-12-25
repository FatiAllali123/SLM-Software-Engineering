import { useState } from 'react'
import * as api from '../api/client'
import { ApprovalPanel } from '../components/ApprovalPanel'
import { CodeEditor } from '../components/CodeEditor'
import { ErrorBanner } from '../components/ErrorBanner'
import { ExecutionResult } from '../components/ExecutionResult'
import { ScenarioPicker } from '../components/ScenarioPicker'
import { IS_DEMO } from '../config'
import { demoDecision, executeScenarios, genDemoId, wait } from '../demo/demoData'
import { useHistory } from '../state/history'
import type { ApiError, ApprovalState, Envelope, ExecuteResult } from '../types/api'

const DEFAULT_CODE = executeScenarios[0]?.sampleCode ?? "print('bonjour')\n"

export function ExecutePage() {
  const { record } = useHistory()
  const [code, setCode] = useState(DEFAULT_CODE)
  const [timeoutS, setTimeoutS] = useState(5)
  const [scenarioId, setScenarioId] = useState(executeScenarios[0]?.id ?? 'ok')
  const [submitting, setSubmitting] = useState(false)
  const [busy, setBusy] = useState(false)
  const [envelope, setEnvelope] = useState<Envelope<ExecuteResult> | null>(null)
  const [decisionError, setDecisionError] = useState<ApiError | undefined>(undefined)

  function selectScenario(id: string) {
    setScenarioId(id)
    const scenario = executeScenarios.find((s) => s.id === id)
    if (scenario) setCode(scenario.sampleCode)
  }

  async function handleSubmit() {
    if (!code.trim() || submitting) return
    setSubmitting(true)
    try {
      let result: Envelope<ExecuteResult>
      if (IS_DEMO) {
        await wait(400)
        const scenario = executeScenarios.find((s) => s.id === scenarioId) ?? executeScenarios[0]
        result = scenario.envelope(genDemoId())
      } else {
        result = await api.execute({ code, language: 'python', timeout_s: timeoutS })
      }
      record({ requestId: result.request_id, task: 'execute', status: result.status, time: new Date().toISOString() })
      setEnvelope(result)
    } finally {
      setSubmitting(false)
    }
  }

  async function handleDecision(approved: boolean) {
    if (!envelope?.approval) return
    setBusy(true)
    setDecisionError(undefined)
    try {
      let decision: Envelope<unknown>
      if (IS_DEMO) {
        await wait(500)
        decision = demoDecision('execute', approved, envelope.approval.reasons)
      } else {
        decision = await api.decideApproval(envelope.approval.decision_url, approved, 'execute')
      }
      record({ requestId: decision.request_id, task: 'execute', status: decision.status, time: new Date().toISOString() })

      if (decision.error) {
        setDecisionError(decision.error)
        return
      }

      const newState: ApprovalState = decision.approval?.state ?? (approved ? 'approved' : 'rejected')
      setEnvelope((prev) => (prev ? { ...prev, status: 'ok', approval: { ...prev.approval!, state: newState } } : prev))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="page">
      <div className="page-header">
        <h1 className="display">Exécuter du code</h1>
        <p className="subtitle">Le code est exécuté isolément, dans un bac à sable sans accès réseau.</p>
      </div>

      <div className="two-col">
        <CodeEditor filename="script.py" value={code} onChange={setCode} placeholder="Collez le code Python à exécuter…" />
        <div>
          <p className="field-label">Délai maximal (secondes)</p>
          <input
            type="number"
            min={1}
            max={30}
            className="number-input"
            value={timeoutS}
            onChange={(e) => setTimeoutS(Number(e.target.value) || 1)}
            style={{ marginBottom: 24 }}
          />

          {IS_DEMO && (
            <div style={{ marginBottom: 24 }}>
              <ScenarioPicker
                options={executeScenarios.map((s) => ({ id: s.id, label: s.label }))}
                selectedId={scenarioId}
                onSelect={selectScenario}
              />
            </div>
          )}

          <button className="btn btn-primary btn-block" disabled={!code.trim() || submitting} onClick={handleSubmit}>
            {submitting ? <span className="spinner" /> : null}
            Exécuter →
          </button>
        </div>
      </div>

      {envelope && (
        <div className="section">
          <h2 className="section-title">Résultat</h2>
          {envelope.error ? (
            <ErrorBanner error={envelope.error} requestId={envelope.request_id} />
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              {envelope.approval && (
                <>
                  {decisionError && <ErrorBanner error={decisionError} />}
                  <ApprovalPanel
                    reasons={envelope.approval.reasons}
                    state={envelope.approval.state}
                    busy={busy}
                    onApprove={() => handleDecision(true)}
                    onReject={() => handleDecision(false)}
                  />
                </>
              )}
              {envelope.result && <ExecutionResult execution={envelope.result} />}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
