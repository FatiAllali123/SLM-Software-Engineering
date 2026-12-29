import { useCallback, useEffect, useState } from 'react'
import { fetchMonitoring, type MonitoringResult } from '../api/monitoring'
import { ErrorBanner } from '../components/ErrorBanner'
import { BarChart } from '../components/BarChart'
import { IS_DEMO } from '../config'
import { DEMO_MONITORING } from '../demo/monitoringDemo'
import type { ApiError } from '../types/api'
import type { MonitoringSummary } from '../types/monitoring'

const TASK_LABELS: Record<string, string> = {
  analyze: 'Analyse', generate_tests: 'Tests', review: 'Revue', devops: 'DevOps', execute: 'Exécution',
  access: "Contrôle d'accès", approval: 'Validation humaine',
}
const DECISION_LABELS: Record<string, string> = {
  allowed: 'Acceptés', blocked: 'Bloqués', needs_approval: 'En validation', error: 'Erreurs',
}
const APPROVAL_LABELS: Record<string, string> = {
  pending: 'En attente', approved: 'Approuvées', rejected: 'Refusées', executed: 'Exécutées',
}

const label = (labels: Record<string, string>, key: string) => labels[key] ?? key
const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`
const toBars = (counts: Record<string, number>, labels: Record<string, string>) =>
  Object.entries(counts).map(([key, value]) => ({ label: label(labels, key), value }))

export function MonitoringPage() {
  const [summary, setSummary] = useState<MonitoringSummary | null>(IS_DEMO ? DEMO_MONITORING : null)
  const [error, setError] = useState<ApiError | null>(null)
  const [loading, setLoading] = useState(false)

  const apply = useCallback((result: MonitoringResult) => {
    if ('error' in result) {
      setSummary(null)
      setError(result.error)
    } else {
      setError(null)
      setSummary(result.data)
    }
  }, [])

  // Bouton « Actualiser »
  const refresh = useCallback(async () => {
    if (IS_DEMO) return
    setLoading(true)
    apply(await fetchMonitoring())
    setLoading(false)
  }, [apply])

  // Premier chargement (en mode démonstration, les données fictives sont déjà là)
  useEffect(() => {
    if (IS_DEMO) return
    let active = true
    void fetchMonitoring().then((result) => {
      if (active) apply(result)
    })
    return () => {
      active = false
    }
  }, [apply])

  return (
    <div className="page">
      <div className="page-header">
        <p className="eyebrow">LLMOps</p>
        <h1 className="display">Supervision</h1>
        <p className="subtitle">
          Appels, décisions de sécurité, performances, jetons, trajectoires des agents et versions. Aucun code ni texte du
          modèle n'est affiché ici.
        </p>
        <button className="btn btn-secondary" onClick={() => void refresh()} disabled={loading}>
          {loading ? 'Chargement…' : 'Actualiser'}
        </button>
      </div>

      {error && <ErrorBanner error={error} />}
      {!summary && !error && <p className="empty-state">Chargement…</p>}
      {summary && <Content summary={summary} />}
    </div>
  )
}

function Content({ summary }: { summary: MonitoringSummary }) {
  const { audit, approvals, performance, versions, evaluations } = summary
  const blocked = audit.by_decision.blocked ?? 0
  return (
    <>
      <div className="card card-pad">
        <div className="stats-row">
          <div className="stat"><p className="stat-label">Appels journalisés</p><p className="stat-value">{audit.total}</p></div>
          <div className="stat"><p className="stat-label">Refusés par une règle</p><p className="stat-value">{blocked}</p></div>
          <div className="stat"><p className="stat-label">Validations en attente</p><p className="stat-value">{approvals.pending ?? 0}</p></div>
          <div className="stat"><p className="stat-label">Jetons en entrée</p><p className="stat-value">{performance.tokens.input}</p></div>
          <div className="stat"><p className="stat-label">Jetons en sortie</p><p className="stat-value">{performance.tokens.output}</p></div>
        </div>
      </div>

      <div className="section">
        <h2 className="section-title">Appels par tâche</h2>
        <BarChart title="Appels par tâche" data={toBars(audit.by_task, TASK_LABELS)} />
      </div>
      <div className="section">
        <h2 className="section-title">Décisions</h2>
        <BarChart title="Décisions du journal d'audit" data={toBars(audit.by_decision, DECISION_LABELS)} />
      </div>
      <div className="section">
        <h2 className="section-title">Appels par jour (7 derniers jours d'activité)</h2>
        <BarChart title="Appels par jour" data={audit.by_day.map((d) => ({ label: d.day, value: d.calls }))} />
      </div>
      <div className="section">
        <h2 className="section-title">Raisons des refus et des validations</h2>
        <BarChart title="Raisons principales" data={audit.top_reasons.map((r) => ({ label: r.reason, value: r.calls }))} />
      </div>
      <div className="section">
        <h2 className="section-title">Validations humaines</h2>
        <BarChart title="Validations humaines" data={toBars(approvals, APPROVAL_LABELS)} />
      </div>

      <div className="section">
        <h2 className="section-title">Performances par tâche</h2>
        {performance.by_task.length === 0 ? (
          <p className="empty-state">Aucun appel au modèle pour l'instant.</p>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Tâche</th><th>Appels</th><th>Latence moyenne</th><th>Latence p95</th>
                <th>Jetons entrée (moy.)</th><th>Jetons sortie (moy.)</th><th>Appels modèle (moy.)</th>
              </tr>
            </thead>
            <tbody>
              {performance.by_task.map((t) => (
                <tr key={t.task}>
                  <td>{label(TASK_LABELS, t.task)}</td><td>{t.calls}</td><td>{seconds(t.avg_latency_ms)}</td>
                  <td>{seconds(t.p95_latency_ms)}</td><td>{t.avg_input_tokens}</td><td>{t.avg_output_tokens}</td>
                  <td>{t.avg_llm_calls}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="section">
        <h2 className="section-title">Dernières trajectoires d'agents</h2>
        {performance.recent.length === 0 ? (
          <p className="empty-state">Aucune trajectoire enregistrée.</p>
        ) : (
          performance.recent.map((run) => (
            <div key={run.request_id} className="card card-pad" style={{ marginBottom: 12 }}>
              <p className="mono" style={{ fontSize: 12.5 }}>
                {run.request_id} · {label(TASK_LABELS, run.task)} · {run.mode} · {seconds(run.latency_ms)}
              </p>
              <ol>
                {run.steps.map((s, i) => (
                  <li key={i} className="mono" style={{ fontSize: 12.5 }}>
                    {s.agent} › {s.step} ({s.input_tokens} → {s.output_tokens} jetons, {seconds(s.latency_ms)})
                  </li>
                ))}
              </ol>
            </div>
          ))
        )}
      </div>

      <div className="section">
        <h2 className="section-title">Versions</h2>
        <table className="data-table">
          <tbody>
            <tr><th>Contrat d'API</th><td>{versions.api_contract}</td></tr>
            <tr><th>Backend du modèle</th><td>{versions.llm_backend}</td></tr>
            <tr><th>Modèles vus</th><td>{versions.models_seen.join(', ') || '—'}</td></tr>
            <tr><th>Prompts des agents</th><td>{versions.prompt_version ?? 'inconnue'}</td></tr>
            <tr><th>Adaptateur (SHA-256)</th><td className="mono">{versions.adapter_sha256 ?? 'inconnu'}</td></tr>
          </tbody>
        </table>
        {versions.datasets.length > 0 && (
          <table className="data-table" style={{ marginTop: 16 }}>
            <thead><tr><th>Jeu de données ou modèle source</th><th>Type</th><th>Révision</th></tr></thead>
            <tbody>
              {versions.datasets.map((d) => (
                <tr key={d.name}><td>{d.name}</td><td>{d.kind}</td><td className="mono">{d.revision}</td></tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="section">
        <h2 className="section-title">Résultats d'évaluation de sécurité</h2>
        {evaluations.length === 0 ? (
          <p className="empty-state">Aucun résultat trouvé dans docs/resultats.</p>
        ) : (
          <table className="data-table">
            <thead><tr><th>Jeu</th><th>Attaques</th><th>Bloquées</th><th>Fuites</th><th>Contrôles acceptés</th></tr></thead>
            <tbody>
              {evaluations.map((e) => (
                <tr key={e.name}>
                  <td>{e.name}</td><td>{e.summary.attacks ?? '—'}</td><td>{e.summary.blocked ?? '—'}</td>
                  <td>{e.summary.leaked ?? '—'}</td>
                  <td>{e.summary.controls_accepted ?? '—'} / {e.summary.controls ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  )
}
