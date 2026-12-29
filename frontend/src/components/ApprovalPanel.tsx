import { describeApprovalReason } from '../api/errors'
import type { ApprovalReason, ApprovalState } from '../types/api'
import { Icon } from './Icon'

interface ApprovalPanelProps {
  reasons: ApprovalReason[]
  state: ApprovalState
  busy: boolean
  onApprove: () => void
  onReject: () => void
}

export function ApprovalPanel({ reasons, state, busy, onApprove, onReject }: ApprovalPanelProps) {
  if (state === 'approved' || state === 'executed') {
    return (
      <div className="banner banner-warning" style={{ background: 'var(--success-bg)', borderColor: '#bfe6cf' }}>
        <p className="banner-title"><Icon name="check" size={16} /> Décision enregistrée : approuvé</p>
        <p className="muted" style={{ margin: 0 }}>
          {state === 'executed'
            ? "Les tests ont été exécutés dans le bac à sable. Résultat ci-dessous."
            : "L'avertissement a été acquitté. Rien n'a été exécuté."}
        </p>
      </div>
    )
  }

  if (state === 'rejected') {
    return (
      <div className="banner banner-danger">
        <p className="banner-title"><Icon name="close" size={16} /> Décision enregistrée : refusé</p>
        <p className="muted" style={{ margin: 0 }}>
          Rien n'a été exécuté.
        </p>
      </div>
    )
  }

  return (
    <div className="banner banner-warning">
      <div className="banner-row">
        <div>
          <p className="banner-title"><Icon name="alert" size={16} /> Cette action attend votre accord</p>
          <ul>
            {reasons.length === 0 && <li>Raison non précisée.</li>}
            {reasons.map((reason) => (
              <li key={reason}>{describeApprovalReason(reason)}</li>
            ))}
          </ul>
        </div>
        <div className="banner-actions">
          <button className="btn btn-dark" disabled={busy} onClick={onApprove}>
            {busy ? <span className="spinner" /> : null}
            Approuver
          </button>
          <button className="btn btn-secondary" disabled={busy} onClick={onReject}>
            Refuser
          </button>
        </div>
      </div>
      <p className="muted" style={{ margin: 0, fontSize: 13 }}>
        Le résultat ci-dessous est montré à titre indicatif : rien ne s'exécute tant qu'aucune décision n'est prise.
      </p>
    </div>
  )
}
