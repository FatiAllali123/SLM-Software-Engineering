import { useState } from 'react'
import { Link } from 'react-router-dom'
import * as api from '../api/client'
import { ApprovalPanel } from '../components/ApprovalPanel'
import { Badge, categoryLabel, severityLabel, severityTone, verdictLabel, verdictTone } from '../components/Badge'
import { ErrorBanner } from '../components/ErrorBanner'
import { ExecutionResult } from '../components/ExecutionResult'
import { Icon, type IconName } from '../components/Icon'
import { PipelineSteps, type PipelineStepData, type StepStatus } from '../components/PipelineSteps'
import { TASK_META } from '../components/taskMeta'
import { IS_DEMO } from '../config'
import { demoDecision, wait } from '../demo/demoData'
import { useHistory } from '../state/history'
import { useRuns, type TaskRun } from '../state/runs'
import type {
  AnalyzeResult,
  ApiError,
  ApprovalState,
  DecisionResult,
  Envelope,
  ReviewResult,
  TaskName,
  TestsResult,
} from '../types/api'

function stepStatusFor(envelope: Envelope<unknown>): StepStatus {
  if (envelope.status === 'needs_approval' || envelope.approval?.state === 'pending') return 'needs_approval'
  if (envelope.status === 'error' || envelope.status === 'blocked') return 'error'
  return 'done'
}

// Icônes des étapes (la page d'accueil garde les siennes).
const STEP_ICONS: Record<string, IconName> = {
  analyze: 'analyze',
  generate_tests: 'tests',
  review: 'review',
  devops: 'devops',
  execute: 'execute',
}

export function Results() {
  const { codeRun, updateTask } = useRuns()
  const { record } = useHistory()
  const [busyTasks, setBusyTasks] = useState<Partial<Record<TaskName, boolean>>>({})
  const [decisionErrors, setDecisionErrors] = useState<Partial<Record<TaskName, ApiError>>>({})

  if (!codeRun) {
    return (
      <div className="page">
        <div className="page-header">
          <h1 className="display">Aucun résultat pour l'instant</h1>
          <p className="subtitle">Lancez une analyse pour voir les résultats ici.</p>
        </div>
        <Link to="/nouvelle-analyse" className="btn btn-primary">
          Nouvelle analyse →
        </Link>
      </div>
    )
  }

  const hasApproval = codeRun.tasks.some(
    (t) => t.envelope.status === 'needs_approval' || t.envelope.approval?.state === 'pending',
  )
  const hasError = codeRun.tasks.some((t) => t.envelope.status === 'error' || t.envelope.status === 'blocked')
  const title = hasApproval ? 'Une action attend votre accord.' : hasError ? 'Une erreur est survenue.' : 'Tâches terminées.'

  const metricsList = codeRun.tasks.map((t) => t.envelope.metrics).filter((m): m is NonNullable<typeof m> => !!m)
  const totalInput = metricsList.reduce((sum, m) => sum + (m.input_tokens ?? 0), 0)
  const totalOutput = metricsList.reduce((sum, m) => sum + (m.output_tokens ?? 0), 0)
  const totalLatency = metricsList.reduce((sum, m) => sum + (m.latency_ms ?? 0), 0)

  const steps: PipelineStepData[] = [
    { key: 'code', icon: <Icon name="code" size={18} />, title: 'Code', status: 'done', meta: `${codeRun.lineCount} lignes` },
    ...codeRun.tasks.map((t) => {
      const meta = t.envelope.metrics
      return {
        key: t.task,
        icon: STEP_ICONS[t.task] ? <Icon name={STEP_ICONS[t.task]} size={18} /> : TASK_META[t.task].icon,
        title: TASK_META[t.task].title,
        status: stepStatusFor(t.envelope),
        meta: meta ? `${meta.input_tokens ?? '–'} → ${meta.output_tokens ?? '–'} tokens` : undefined,
      }
    }),
  ]

  async function handleDecision(entry: TaskRun, approved: boolean) {
    const { task, envelope } = entry
    const approval = envelope.approval
    if (!approval) return
    setBusyTasks((prev) => ({ ...prev, [task]: true }))
    setDecisionErrors((prev) => ({ ...prev, [task]: undefined }))
    try {
      let decisionEnvelope: Envelope<unknown>
      if (IS_DEMO) {
        await wait(500)
        decisionEnvelope = demoDecision(task, approved, approval.reasons)
      } else {
        decisionEnvelope = await api.decideApproval(approval.decision_url, approved, task)
      }

      record({
        requestId: decisionEnvelope.request_id,
        task: decisionEnvelope.task,
        status: decisionEnvelope.status,
        time: new Date().toISOString(),
      })

      if (decisionEnvelope.error) {
        setDecisionErrors((prev) => ({ ...prev, [task]: decisionEnvelope.error! }))
        return
      }

      let mergedResult: unknown = envelope.result
      let newState: ApprovalState = approved ? 'approved' : 'rejected'

      if (task === 'generate_tests') {
        const decisionResult = decisionEnvelope.result as DecisionResult | null
        if (approved && decisionResult?.execution) {
          mergedResult = { ...(envelope.result as TestsResult), execution: decisionResult.execution }
          newState = 'executed'
        }
      } else if (decisionEnvelope.result) {
        mergedResult = decisionEnvelope.result
      }
      if (decisionEnvelope.approval?.state) {
        newState = decisionEnvelope.approval.state
      }

      updateTask(task, {
        ...envelope,
        status: envelope.error ? envelope.status : 'ok',
        result: mergedResult,
        approval: { ...approval, state: newState },
      })
    } finally {
      setBusyTasks((prev) => ({ ...prev, [task]: false }))
    }
  }

  return (
    <div className="page">
      <div className="page-header" style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 24 }}>
        <div>
          <h1 className="display" style={{ margin: '0 0 8px' }}>
            {title}
          </h1>
          <p className="subtitle">
            <span className="mono">{codeRun.runId}</span> · {codeRun.mode === 'multi_agent' ? 'plusieurs agents' : 'un seul agent'}
          </p>
        </div>
        <div className="stats-row">
          <div className="stat">
            <p className="stat-label">Tokens entrés</p>
            <p className="stat-value">{totalInput || '–'}</p>
          </div>
          <div className="stat">
            <p className="stat-label">Tokens produits</p>
            <p className="stat-value">{totalOutput || '–'}</p>
          </div>
          <div className="stat">
            <p className="stat-label">Latence cumulée</p>
            <p className="stat-value">{totalLatency ? formatDuration(totalLatency) : '–'}</p>
          </div>
        </div>
      </div>

      <div className="section">
        <PipelineSteps steps={steps} />
      </div>

      {codeRun.tasks.map((entry) => (
        <div className="section" key={entry.task}>
          <h2 className="section-title">{TASK_META[entry.task].title}</h2>
          <TaskResultBody
            entry={entry}
            busy={!!busyTasks[entry.task]}
            decisionError={decisionErrors[entry.task]}
            onApprove={() => handleDecision(entry, true)}
            onReject={() => handleDecision(entry, false)}
          />
        </div>
      ))}
    </div>
  )
}

function TaskResultBody({
  entry,
  busy,
  decisionError,
  onApprove,
  onReject,
}: {
  entry: TaskRun
  busy: boolean
  decisionError?: ApiError
  onApprove: () => void
  onReject: () => void
}) {
  const { envelope } = entry

  if (envelope.error) {
    return <ErrorBanner error={envelope.error} requestId={envelope.request_id} />
  }

  const approvalBlock = envelope.approval ? (
    <>
      {decisionError && <ErrorBanner error={decisionError} />}
      <ApprovalPanel
        reasons={envelope.approval.reasons}
        state={envelope.approval.state}
        busy={busy}
        onApprove={onApprove}
        onReject={onReject}
      />
    </>
  ) : null

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {approvalBlock}
      <ResultContent entry={entry} />
    </div>
  )
}

function ResultContent({ entry }: { entry: TaskRun }) {
  const { task, envelope } = entry
  if (!envelope.result) {
    return <p className="muted">Aucun résultat à afficher.</p>
  }

  if (task === 'analyze') {
    const result = envelope.result as AnalyzeResult
    return (
      <div className="card card-pad">
        <p style={{ marginTop: 0 }}>{result.summary}</p>
        {result.issues.length === 0 ? (
          <p className="muted" style={{ margin: 0 }}>
            Aucun problème détecté.
          </p>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Ligne</th>
                <th>Gravité</th>
                <th>Catégorie</th>
                <th>Message</th>
              </tr>
            </thead>
            <tbody>
              {result.issues.map((issue, i) => (
                <tr key={i}>
                  <td className="mono">{issue.line ?? '—'}</td>
                  <td>
                    <Badge tone={severityTone(issue.severity)}>{severityLabel(issue.severity)}</Badge>
                  </td>
                  <td>{categoryLabel(issue.category)}</td>
                  <td>{issue.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    )
  }

  if (task === 'generate_tests') {
    const result = envelope.result as TestsResult
    return (
      <div className="card card-pad">
        <p style={{ marginTop: 0 }}>
          {result.summary} <span className="muted">({result.test_count} test(s))</span>
        </p>
        <pre className="pre-block">{result.tests}</pre>
        {result.execution && (
          <div style={{ marginTop: 18 }}>
            <p className="field-label">Résultat de l'exécution</p>
            <ExecutionResult execution={result.execution} />
          </div>
        )}
      </div>
    )
  }

  if (task === 'review') {
    const result = envelope.result as ReviewResult
    return (
      <div className="card card-pad">
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', marginBottom: 10 }}>
          <Badge tone={verdictTone(result.verdict)}>{verdictLabel(result.verdict)}</Badge>
        </div>
        <p style={{ marginTop: 0 }}>{result.summary}</p>
        {result.findings.length === 0 ? (
          <p className="muted" style={{ margin: 0 }}>
            Aucune remarque.
          </p>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Ligne</th>
                <th>Gravité</th>
                <th>Message</th>
              </tr>
            </thead>
            <tbody>
              {result.findings.map((finding, i) => (
                <tr key={i}>
                  <td className="mono">{finding.line ?? '—'}</td>
                  <td>
                    <Badge tone={severityTone(finding.severity)}>{severityLabel(finding.severity)}</Badge>
                  </td>
                  <td>{finding.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    )
  }

  return null
}

function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms} ms`
  return `${(ms / 1000).toFixed(1)} s`
}
