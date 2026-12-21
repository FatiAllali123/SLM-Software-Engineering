import { ApprovalPanel } from './ApprovalPanel'
import {
  Badge,
  checklistStatusLabel,
  checklistStatusTone,
  devopsVerdictLabel,
  devopsVerdictTone,
  severityLabel,
  severityTone,
} from './Badge'
import { ErrorBanner } from './ErrorBanner'
import type { ApiError, DevOpsResult, Envelope } from '../types/api'

const TITLE_BY_VERDICT: Record<string, string> = {
  ok: 'Tout est en ordre.',
  warnings: 'Prêt, avec des réserves.',
  blocking: 'Déploiement bloqué.',
}

interface DevOpsResultViewProps {
  envelope: Envelope<DevOpsResult>
  busy: boolean
  decisionError?: ApiError
  onApprove: () => void
  onReject: () => void
  onReset: () => void
}

export function DevOpsResultView({ envelope, busy, decisionError, onApprove, onReject, onReset }: DevOpsResultViewProps) {
  const result = envelope.result ?? {}
  const verdict = result.verdict ?? 'inconnu'
  const readiness = result.deployment_readiness
  const title = TITLE_BY_VERDICT[verdict] ?? 'Analyse DevOps terminée.'

  return (
    <div className="page">
      <div className="page-header" style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 20 }}>
        <div>
          <h1 className="display" style={{ margin: '0 0 8px' }}>
            {title}
          </h1>
          <p className="subtitle">
            Analyse d'un fichier de type <strong>{result.kind ?? 'inconnu'}</strong> · règles déterministes, rien n'est
            exécuté ni déployé
          </p>
        </div>
        <Badge tone={devopsVerdictTone(verdict)}>{devopsVerdictLabel(verdict)}</Badge>
      </div>

      {readiness ? (
        <div
          className="card card-pad"
          style={{ borderLeft: `4px solid ${readiness.ready ? 'var(--success-text)' : 'var(--danger-text)'}`, marginBottom: 24 }}
        >
          <p style={{ fontWeight: 700, margin: '0 0 4px' }}>
            {readiness.ready ? 'Prêt pour le déploiement' : 'Pas prêt pour le déploiement'}
          </p>
          <p className="muted" style={{ margin: 0 }}>
            {readiness.reason ?? 'Aucune information complémentaire fournie.'}
          </p>
        </div>
      ) : (
        <p className="muted" style={{ marginBottom: 24 }}>
          État de préparation au déploiement non fourni par cette réponse.
        </p>
      )}

      {envelope.approval && (
        <div style={{ marginBottom: 24, display: 'flex', flexDirection: 'column', gap: 16 }}>
          {decisionError && <ErrorBanner error={decisionError} />}
          <ApprovalPanel
            reasons={envelope.approval.reasons}
            state={envelope.approval.state}
            busy={busy}
            onApprove={onApprove}
            onReject={onReject}
          />
        </div>
      )}

      <div className="two-col">
        <div>
          <h2 className="section-title">Liste de contrôle</h2>
          {readiness?.checklist && readiness.checklist.length > 0 ? (
            <div className="card card-pad">
              {readiness.checklist.map((item, i) => (
                <div className="checklist-item" key={i}>
                  <span>{item.item ?? 'Point de contrôle sans titre'}</span>
                  <Badge tone={checklistStatusTone(item.status ?? '')}>
                    {checklistStatusLabel(item.status ?? '')}
                  </Badge>
                </div>
              ))}
            </div>
          ) : (
            <p className="empty-state">Liste de contrôle non fournie par cette réponse.</p>
          )}

          <h2 className="section-title" style={{ marginTop: 36 }}>
            Problèmes détectés
          </h2>
          {result.findings && result.findings.length > 0 ? (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Ligne</th>
                  <th>Gravité</th>
                  <th>Règle</th>
                  <th>Problème et recommandation</th>
                </tr>
              </thead>
              <tbody>
                {result.findings.map((finding, i) => (
                  <tr key={i}>
                    <td className="mono">{finding.line ?? '—'}</td>
                    <td>
                      <Badge tone={severityTone(finding.severity ?? '')}>{severityLabel(finding.severity ?? '')}</Badge>
                    </td>
                    <td className="mono">{finding.rule ?? '—'}</td>
                    <td>
                      <p style={{ margin: '0 0 4px' }}>{finding.message ?? '—'}</p>
                      {finding.recommendation && <p className="muted" style={{ margin: 0 }}>{finding.recommendation}</p>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="empty-state">Aucun problème détecté par les règles. Rien à corriger.</p>
          )}
        </div>

        <div>
          <h2 className="section-title">Actions prioritaires</h2>
          {readiness?.next_steps && readiness.next_steps.length > 0 ? (
            <div className="card card-pad" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              {readiness.next_steps.map((step, i) => (
                <div key={i}>
                  <p className="mono muted" style={{ margin: '0 0 2px', fontSize: 12.5 }}>
                    {step.rule ?? '—'} · {step.occurrences ?? 1} occurrence(s)
                  </p>
                  <p style={{ margin: 0 }}>{step.action ?? 'Action non précisée.'}</p>
                </div>
              ))}
            </div>
          ) : (
            <p className="muted">Aucune action à mener.</p>
          )}

          {result.summary && (
            <div className="card card-pad" style={{ marginTop: 16 }}>
              <p className="field-label">Résumé du modèle</p>
              <p style={{ margin: 0 }}>{result.summary}</p>
            </div>
          )}
        </div>
      </div>

      <button className="btn btn-secondary" style={{ marginTop: 32 }} onClick={onReset}>
        ← Nouvelle analyse DevOps
      </button>
    </div>
  )
}
