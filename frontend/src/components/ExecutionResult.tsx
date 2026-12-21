import type { ExecuteResult } from '../types/api'

export function ExecutionResult({ execution }: { execution: ExecuteResult }) {
  return (
    <div className="card card-pad">
      <div className="stats-row" style={{ marginBottom: 14 }}>
        <div className="stat">
          <p className="stat-label">Code de sortie</p>
          <p className="stat-value">{execution.exit_code}</p>
        </div>
        <div className="stat">
          <p className="stat-label">Durée</p>
          <p className="stat-value">{execution.duration_ms} ms</p>
        </div>
        <div className="stat">
          <p className="stat-label">Dépassement</p>
          <p className="stat-value">{execution.timed_out ? 'Oui' : 'Non'}</p>
        </div>
      </div>
      <p className="field-label">Sortie standard</p>
      <pre className="pre-block">{execution.stdout || '(vide)'}</pre>
      <p className="field-label" style={{ marginTop: 14 }}>
        Erreur standard
      </p>
      <pre className="pre-block">{execution.stderr || '(vide)'}</pre>
    </div>
  )
}
