import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { ErrorBanner } from './ErrorBanner'

describe('ErrorBanner', () => {
  it("affiche un message clair en français et jamais de trace brute", () => {
    render(
      <ErrorBanner
        error={{ code: 'CODE_TOO_LARGE', message: 'raw backend message not shown' }}
        requestId="req-123"
      />,
    )

    expect(screen.getByText(/dépasse la taille maximale autorisée/i)).toBeInTheDocument()
    expect(screen.getByText(/CODE_TOO_LARGE/)).toBeInTheDocument()
    expect(screen.getByText(/req-123/)).toBeInTheDocument()
    expect(screen.queryByText(/raw backend message not shown/)).not.toBeInTheDocument()
  })

  it('retombe sur le message brut pour un code inconnu', () => {
    render(<ErrorBanner error={{ code: 'SOMETHING_NEW', message: 'Message spécifique du backend.' }} />)
    expect(screen.getByText(/Message spécifique du backend\./)).toBeInTheDocument()
  })
})
