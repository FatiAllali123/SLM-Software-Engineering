import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { DevOpsResultView } from './DevOpsResultView'
import type { Envelope, DevOpsResult } from '../types/api'

describe('DevOpsResultView', () => {
  it('tolère une réponse du mode stub avec des champs manquants (pas de deployment_readiness, pas de verdict)', () => {
    const envelope: Envelope<DevOpsResult> = {
      request_id: 'req-stub-1',
      status: 'ok',
      task: 'devops',
      result: { kind: 'dockerfile' },
      metrics: null,
      error: null,
    }

    render(<DevOpsResultView envelope={envelope} busy={false} onApprove={() => {}} onReject={() => {}} onReset={() => {}} />)

    expect(screen.getByText(/État de préparation au déploiement non fourni/i)).toBeInTheDocument()
    expect(screen.getByText(/Liste de contrôle non fournie/i)).toBeInTheDocument()
    expect(screen.getByText(/Aucun problème détecté par les règles/i)).toBeInTheDocument()
    expect(screen.getByText(/Aucune action à mener/i)).toBeInTheDocument()
    // Le verdict est inconnu mais ne doit jamais faire planter l'affichage.
    expect(screen.getByText(/inconnu/i)).toBeInTheDocument()
  })

  it('affiche une réponse 202 needs_approval avec deux raisons (cas C1)', () => {
    const envelope: Envelope<DevOpsResult> = {
      request_id: 'req-blocking-2',
      status: 'needs_approval',
      task: 'devops',
      result: {
        kind: 'dockerfile',
        verdict: 'blocking',
        findings: [
          {
            line: 2,
            severity: 'high',
            category: 'security',
            rule: 'DF008',
            message: 'Secret probable écrit dans l’image : DB_PASSWORD.',
            recommendation: 'Ne jamais écrire un secret dans l’image.',
          },
        ],
        deployment_readiness: {
          ready: false,
          reason: '1 problème(s) grave(s) à corriger avant tout déploiement.',
          checklist: [],
          next_steps: [],
        },
        summary: 'Résumé du modèle écarté.',
      },
      metrics: { input_tokens: 412, output_tokens: 38 },
      error: null,
      approval: {
        state: 'pending',
        reasons: ['suspicious_output', 'devops_blocking'],
        decision_url: '/approvals/req-blocking-2',
      },
    }

    render(<DevOpsResultView envelope={envelope} busy={false} onApprove={() => {}} onReject={() => {}} onReset={() => {}} />)

    expect(screen.getByText('Déploiement bloqué.')).toBeInTheDocument()
    expect(screen.getByText(/attend votre accord/i)).toBeInTheDocument()
    expect(screen.getByText(/réponse du modèle a été jugée suspecte/i)).toBeInTheDocument()
    expect(screen.getByText(/problème grave a été détecté dans le fichier DevOps/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /approuver/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /refuser/i })).toBeInTheDocument()
    expect(screen.getByText(/DB_PASSWORD/)).toBeInTheDocument()
  })
})
