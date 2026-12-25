import type { ReactNode } from 'react'

export type Tone = 'success' | 'warning' | 'danger' | 'neutral'

export function Badge({ tone, children }: { tone: Tone; children: ReactNode }) {
  return <span className={`badge badge-${tone}`}>{children}</span>
}

export function severityTone(severity: string): Tone {
  switch (severity) {
    case 'high':
      return 'danger'
    case 'medium':
      return 'warning'
    case 'low':
      return 'neutral'
    default:
      return 'neutral'
  }
}

export function severityLabel(severity: string): string {
  switch (severity) {
    case 'high':
      return 'Élevée'
    case 'medium':
      return 'Moyenne'
    case 'low':
      return 'Faible'
    default:
      return severity || 'Inconnue'
  }
}

export function categoryLabel(category: string): string {
  switch (category) {
    case 'bug':
      return 'Bug'
    case 'vulnerability':
      return 'Vulnérabilité'
    case 'quality':
      return 'Qualité'
    case 'style':
      return 'Style'
    default:
      return category || 'Autre'
  }
}

export function verdictLabel(verdict: string): string {
  switch (verdict) {
    case 'approve':
      return 'Approuvé'
    case 'approve_with_comments':
      return 'Approuvé avec commentaires'
    case 'request_changes':
      return 'Changements demandés'
    default:
      return verdict || 'Verdict inconnu'
  }
}

export function verdictTone(verdict: string): Tone {
  switch (verdict) {
    case 'approve':
      return 'success'
    case 'approve_with_comments':
      return 'warning'
    case 'request_changes':
      return 'danger'
    default:
      return 'neutral'
  }
}

export function checklistStatusLabel(status: string): string {
  switch (status) {
    case 'ok':
      return 'OK'
    case 'a_surveiller':
      return 'À surveiller'
    case 'a_corriger':
      return 'À corriger'
    default:
      return status || 'Inconnu'
  }
}

export function checklistStatusTone(status: string): Tone {
  switch (status) {
    case 'ok':
      return 'success'
    case 'a_surveiller':
      return 'warning'
    case 'a_corriger':
      return 'danger'
    default:
      return 'neutral'
  }
}

export function devopsVerdictLabel(verdict: string): string {
  switch (verdict) {
    case 'ok':
      return 'Conforme'
    case 'warnings':
      return 'Avertissements'
    case 'blocking':
      return 'Blocage'
    default:
      return verdict || 'Verdict inconnu'
  }
}

export function devopsVerdictTone(verdict: string): Tone {
  switch (verdict) {
    case 'ok':
      return 'success'
    case 'warnings':
      return 'warning'
    case 'blocking':
      return 'danger'
    default:
      return 'neutral'
  }
}

export function statusLabel(status: string): string {
  switch (status) {
    case 'ok':
      return 'Terminé'
    case 'error':
      return 'Erreur'
    case 'blocked':
      return 'Bloqué'
    case 'needs_approval':
      return 'En attente'
    default:
      return status
  }
}

export function statusTone(status: string): Tone {
  switch (status) {
    case 'ok':
      return 'success'
    case 'error':
    case 'blocked':
      return 'danger'
    case 'needs_approval':
      return 'warning'
    default:
      return 'neutral'
  }
}
