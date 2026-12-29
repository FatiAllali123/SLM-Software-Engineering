import type { ReactNode } from 'react'
import { Badge, type Tone } from './Badge'

export type StepStatus = 'waiting' | 'running' | 'done' | 'needs_approval' | 'error'

export interface PipelineStepData {
  key: string
  icon: ReactNode
  title: string
  status: StepStatus
  meta?: string
}

function statusBadge(status: StepStatus): { label: string; tone: Tone } {
  switch (status) {
    case 'done':
      return { label: 'Terminé', tone: 'success' }
    case 'running':
      return { label: 'En cours', tone: 'neutral' }
    case 'needs_approval':
      return { label: 'En attente', tone: 'warning' }
    case 'error':
      return { label: 'Erreur', tone: 'danger' }
    default:
      return { label: 'En file', tone: 'neutral' }
  }
}

export function PipelineSteps({ steps }: { steps: PipelineStepData[] }) {
  return (
    <div className="pipeline">
      {steps.map((step) => {
        const badge = statusBadge(step.status)
        return (
          <div
            key={step.key}
            className={`pipeline-step${step.status === 'needs_approval' ? ' highlight' : ''}`}
          >
            <div className="pipeline-step-top">
              <span className="pipeline-step-icon" style={{ display: 'inline-flex' }}>{step.icon}</span>
              <Badge tone={badge.tone}>{badge.label}</Badge>
            </div>
            <p className="pipeline-step-title">{step.title}</p>
            {step.meta && <p className="pipeline-step-meta">{step.meta}</p>}
          </div>
        )
      })}
    </div>
  )
}
