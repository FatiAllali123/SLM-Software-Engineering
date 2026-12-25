import { useState } from 'react'
import * as api from '../api/client'
import { CodeEditor } from '../components/CodeEditor'
import { DevOpsResultView } from '../components/DevOpsResultView'
import { ErrorBanner } from '../components/ErrorBanner'
import { ScenarioPicker } from '../components/ScenarioPicker'
import { IS_DEMO } from '../config'
import { demoDecision, devopsScenarios, genDemoId, wait } from '../demo/demoData'
import { useHistory } from '../state/history'
import type { ApiError, ApprovalState, DevOpsResult, Envelope, Mode } from '../types/api'

const DEFAULT_CODE = devopsScenarios[1]?.sampleCode ?? ''

export function DevOpsPage() {
  const { record } = useHistory()
  const [code, setCode] = useState(DEFAULT_CODE)
  const [mode, setMode] = useState<Mode>('single_agent')
  const [scenarioId, setScenarioId] = useState(devopsScenarios[1]?.id ?? 'ok')
  const [submitting, setSubmitting] = useState(false)
  const [busy, setBusy] = useState(false)
  const [envelope, setEnvelope] = useState<Envelope<DevOpsResult> | null>(null)
  const [decisionError, setDecisionError] = useState<ApiError | undefined>(undefined)

  function selectScenario(id: string) {
    setScenarioId(id)
    const scenario = devopsScenarios.find((s) => s.id === id)
    if (scenario) setCode(scenario.sampleCode)
  }

  async function handleSubmit() {
    if (!code.trim() || submitting) return
    setSubmitting(true)
    try {
      let result: Envelope<DevOpsResult>
      if (IS_DEMO) {
        await wait(500)
        const scenario = devopsScenarios.find((s) => s.id === scenarioId) ?? devopsScenarios[0]
        result = scenario.envelope(genDemoId())
      } else {
        result = await api.runDevOps({ code, language: 'devops', mode })
      }
      record({ requestId: result.request_id, task: 'devops', status: result.status, time: new Date().toISOString() })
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
        decision = demoDecision('devops', approved, envelope.approval.reasons)
      } else {
        decision = await api.decideApproval(envelope.approval.decision_url, approved, 'devops')
      }
      record({ requestId: decision.request_id, task: 'devops', status: decision.status, time: new Date().toISOString() })

      if (decision.error) {
        setDecisionError(decision.error)
        return
      }

      const newState: ApprovalState = decision.approval?.state ?? (approved ? 'approved' : 'rejected')
      setEnvelope((prev) =>
        prev
          ? {
              ...prev,
              status: 'ok',
              approval: { ...prev.approval!, state: newState },
            }
          : prev,
      )
    } finally {
      setBusy(false)
    }
  }

  if (!envelope) {
    return (
      <div className="page">
        <div className="page-header">
          <h1 className="display">Analyser un fichier DevOps</h1>
          <p className="subtitle">Dockerfile, workflow CI ou journal de build · règles déterministes, rien n'est exécuté.</p>
        </div>
        <div className="two-col">
          <CodeEditor
            filename="Dockerfile"
            value={code}
            onChange={setCode}
            placeholder="Collez le contenu d'un Dockerfile, d'un workflow CI ou d'un journal…"
          />
          <div>
            <p className="field-label">Fonctionnement</p>
            <div className="segmented" style={{ marginBottom: 24 }}>
              <button type="button" className={mode === 'multi_agent' ? 'active' : ''} onClick={() => setMode('multi_agent')}>
                Plusieurs agents
              </button>
              <button type="button" className={mode === 'single_agent' ? 'active' : ''} onClick={() => setMode('single_agent')}>
                Un seul agent
              </button>
            </div>
            {IS_DEMO && (
              <div style={{ marginBottom: 24 }}>
                <ScenarioPicker
                  options={devopsScenarios.map((s) => ({ id: s.id, label: s.label }))}
                  selectedId={scenarioId}
                  onSelect={selectScenario}
                />
              </div>
            )}
            <button className="btn btn-primary btn-block" disabled={!code.trim() || submitting} onClick={handleSubmit}>
              {submitting ? <span className="spinner" /> : null}
              Lancer l'analyse DevOps →
            </button>
          </div>
        </div>
      </div>
    )
  }

  if (envelope.error) {
    return (
      <div className="page">
        <div className="page-header">
          <h1 className="display">Une erreur est survenue</h1>
        </div>
        <ErrorBanner error={envelope.error} requestId={envelope.request_id} />
        <button className="btn btn-secondary" style={{ marginTop: 20 }} onClick={() => setEnvelope(null)}>
          ← Nouvelle analyse DevOps
        </button>
      </div>
    )
  }

  return (
    <DevOpsResultView
      envelope={envelope}
      busy={busy}
      decisionError={decisionError}
      onApprove={() => handleDecision(true)}
      onReject={() => handleDecision(false)}
      onReset={() => setEnvelope(null)}
    />
  )
}
