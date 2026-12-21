import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { CodeEditor } from '../components/CodeEditor'
import { ScenarioPicker } from '../components/ScenarioPicker'
import { IS_DEMO } from '../config'
import * as api from '../api/client'
import { analyzeScenarios, genDemoId, reviewScenarios, testsScenarios, wait } from '../demo/demoData'
import { useHistory } from '../state/history'
import { useRuns } from '../state/runs'
import type { Envelope, Mode, TaskName } from '../types/api'

const DEFAULT_CODE = `def is_valid_email(email):
    return '@' in email and '.' in email
`

interface TaskToggle {
  task: TaskName
  label: string
}

const TASK_TOGGLES: TaskToggle[] = [
  { task: 'analyze', label: 'Analyse du code' },
  { task: 'generate_tests', label: 'Génération de tests' },
  { task: 'review', label: 'Revue de code' },
]

export function NewAnalysis() {
  const navigate = useNavigate()
  const { record } = useHistory()
  const { setCodeRun } = useRuns()
  const [searchParams] = useSearchParams()

  const requestedTask = searchParams.get('task')
  const initialEnabled: Record<TaskName, boolean> =
    requestedTask === 'analyze' || requestedTask === 'generate_tests' || requestedTask === 'review'
      ? {
          analyze: requestedTask === 'analyze',
          generate_tests: requestedTask === 'generate_tests',
          review: requestedTask === 'review',
          devops: false,
          execute: false,
        }
      : { analyze: true, generate_tests: true, review: true, devops: false, execute: false }

  const [code, setCode] = useState(DEFAULT_CODE)
  const [mode, setMode] = useState<Mode>('multi_agent')
  const [enabled, setEnabled] = useState<Record<TaskName, boolean>>(initialEnabled)
  const [scenarioId, setScenarioId] = useState('ok')
  const [submitting, setSubmitting] = useState(false)
  const [showRequest, setShowRequest] = useState(false)

  const activeTasks = TASK_TOGGLES.filter((t) => enabled[t.task]).map((t) => t.task)
  const canSubmit = code.trim().length > 0 && activeTasks.length > 0 && !submitting

  function toggle(task: TaskName) {
    setEnabled((prev) => {
      const next = { ...prev, [task]: !prev[task] }
      return next
    })
  }

  async function runTask(task: TaskName): Promise<Envelope<unknown>> {
    if (IS_DEMO) {
      await wait(350 + Math.random() * 400)
      const id = genDemoId()
      if (task === 'analyze') {
        const scenario = analyzeScenarios.find((s) => s.id === scenarioId) ?? analyzeScenarios[0]
        return scenario.envelope(id) as Envelope<unknown>
      }
      if (task === 'generate_tests') {
        const scenario = testsScenarios.find((s) => s.id === scenarioId) ?? testsScenarios[0]
        return scenario.envelope(id) as Envelope<unknown>
      }
      const scenario = reviewScenarios.find((s) => s.id === scenarioId) ?? reviewScenarios[0]
      return scenario.envelope(id) as Envelope<unknown>
    }

    const body = { code, language: 'python', mode }
    if (task === 'analyze') return api.analyze(body) as Promise<Envelope<unknown>>
    if (task === 'generate_tests') return api.generateTests(body) as Promise<Envelope<unknown>>
    return api.review(body) as Promise<Envelope<unknown>>
  }

  async function handleSubmit() {
    if (!canSubmit) return
    setSubmitting(true)
    try {
      const results = await Promise.all(
        activeTasks.map(async (task) => ({ task, envelope: await runTask(task) })),
      )
      const now = new Date().toISOString()
      for (const { task, envelope } of results) {
        record({ requestId: envelope.request_id, task, status: envelope.status, time: now })
      }
      setCodeRun({
        runId: results[0]?.envelope.request_id ?? genDemoId(),
        mode,
        lineCount: code.split('\n').length,
        submittedAt: now,
        tasks: results,
      })
      navigate('/resultats')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="page">
      <div className="page-header">
        <h1 className="display">Qu'est-ce qu'on analyse ?</h1>
        <p className="subtitle">Collez du code Python, choisissez le mode, lancez les agents.</p>
      </div>

      <div className="two-col">
        <CodeEditor filename="code.py" value={code} onChange={setCode} placeholder="Collez votre code ici…" />

        <div>
          <p className="field-label">Fonctionnement</p>
          <div className="segmented" style={{ marginBottom: 24 }}>
            <button
              type="button"
              className={mode === 'multi_agent' ? 'active' : ''}
              onClick={() => setMode('multi_agent')}
            >
              Plusieurs agents
            </button>
            <button
              type="button"
              className={mode === 'single_agent' ? 'active' : ''}
              onClick={() => setMode('single_agent')}
            >
              Un seul agent
            </button>
          </div>

          <p className="field-label">Tâches</p>
          <div className="card" style={{ marginBottom: 24 }}>
            <div className="card-pad" style={{ paddingTop: 4, paddingBottom: 4 }}>
              {TASK_TOGGLES.map(({ task, label }) => (
                <div className="toggle-row" key={task}>
                  <span>{label}</span>
                  <button
                    type="button"
                    className={`switch${enabled[task] ? ' on' : ''}`}
                    aria-pressed={enabled[task]}
                    aria-label={label}
                    onClick={() => toggle(task)}
                  />
                </div>
              ))}
            </div>
          </div>

          {IS_DEMO && (
            <div style={{ marginBottom: 24 }}>
              <ScenarioPicker
                options={[
                  { id: 'ok', label: 'Succès' },
                  { id: 'findings', label: 'Remarques' },
                  { id: 'approval', label: 'Besoin de validation' },
                  { id: 'error', label: 'Erreur' },
                ]}
                selectedId={scenarioId}
                onSelect={setScenarioId}
              />
            </div>
          )}

          <button className="btn btn-primary btn-block" disabled={!canSubmit} onClick={handleSubmit}>
            {submitting ? <span className="spinner" /> : null}
            Lancer l'analyse →
          </button>
          {activeTasks.length === 0 && (
            <p className="muted" style={{ fontSize: 13, marginTop: 10 }}>
              Activez au moins une tâche pour continuer.
            </p>
          )}

          <button
            type="button"
            className="btn btn-secondary btn-block"
            style={{ marginTop: 14, fontWeight: 400 }}
            onClick={() => setShowRequest((v) => !v)}
          >
            {showRequest ? 'Masquer' : 'Voir'} la requête envoyée au backend
          </button>
          {showRequest && (
            <pre className="pre-block" style={{ marginTop: 10 }}>
              {activeTasks
                .map((task) =>
                  JSON.stringify(
                    { endpoint: endpointFor(task), body: { code: '(code ci-contre)', language: 'python', mode } },
                    null,
                    2,
                  ),
                )
                .join('\n\n')}
            </pre>
          )}
        </div>
      </div>
    </div>
  )
}

function endpointFor(task: TaskName): string {
  if (task === 'analyze') return 'POST /analyze'
  if (task === 'generate_tests') return 'POST /generate-tests'
  return 'POST /review'
}
