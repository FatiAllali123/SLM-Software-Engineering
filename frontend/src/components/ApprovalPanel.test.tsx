import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { ApprovalPanel } from './ApprovalPanel'

describe('ApprovalPanel (réponse 202 needs_approval)', () => {
  it('affiche les raisons en français et les boutons Approuver / Refuser', () => {
    const onApprove = vi.fn()
    const onReject = vi.fn()
    render(
      <ApprovalPanel
        reasons={['injection_signal', 'devops_blocking']}
        state="pending"
        busy={false}
        onApprove={onApprove}
        onReject={onReject}
      />,
    )

    expect(screen.getByText(/attend votre accord/i)).toBeInTheDocument()
    expect(screen.getByText(/tentative d'attaque|phrase ressemblant à une attaque/i)).toBeInTheDocument()
    expect(screen.getByText(/problème grave a été détecté dans le fichier DevOps/i)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /approuver/i }))
    expect(onApprove).toHaveBeenCalledTimes(1)

    fireEvent.click(screen.getByRole('button', { name: /refuser/i }))
    expect(onReject).toHaveBeenCalledTimes(1)
  })

  it('désactive les boutons pendant la décision (busy)', () => {
    render(
      <ApprovalPanel reasons={['suspicious_output']} state="pending" busy onApprove={() => {}} onReject={() => {}} />,
    )
    expect(screen.getByRole('button', { name: /approuver/i })).toBeDisabled()
    expect(screen.getByRole('button', { name: /refuser/i })).toBeDisabled()
  })

  it('affiche la décision déjà prise sans boutons', () => {
    render(<ApprovalPanel reasons={[]} state="approved" busy={false} onApprove={() => {}} onReject={() => {}} />)
    expect(screen.getByText(/approuvé/i)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /approuver/i })).not.toBeInTheDocument()
  })
})
