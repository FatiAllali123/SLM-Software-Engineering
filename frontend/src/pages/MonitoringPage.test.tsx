import { afterEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { MonitoringPage } from './MonitoringPage'
import { DEMO_MONITORING } from '../demo/monitoringDemo'

afterEach(() => vi.restoreAllMocks())

function mockFetch(status: number, body: unknown) {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  }))
}

describe('MonitoringPage', () => {
  it('affiche les chiffres, les graphiques et les versions', async () => {
    mockFetch(200, DEMO_MONITORING)
    render(<MonitoringPage />)
    expect(await screen.findByText('Appels journalisés')).toBeInTheDocument()
    expect(screen.getByText('42')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Appels par tâche' })).toBeInTheDocument()
    expect(screen.getByText('v1.8')).toBeInTheDocument()
    expect(screen.getByText(/qwen2.5-coder-1.5b-run1 \(fp32\)|qwen2.5-coder-1.5b-run1/)).toBeInTheDocument()
  })

  it('affiche un texte du serveur comme du texte brut, jamais comme du HTML', async () => {
    const hostile = { ...DEMO_MONITORING, versions: { ...DEMO_MONITORING.versions, llm_backend: '<img src=x onerror=alert(1)>' } }
    mockFetch(200, hostile)
    const { container } = render(<MonitoringPage />)
    await screen.findByText('<img src=x onerror=alert(1)>')
    expect(container.querySelector('img')).toBeNull()
  })

  it('traduit une réponse 401 en message clair, sans afficher le texte du serveur', async () => {
    mockFetch(401, { detail: 'secret interne' })
    render(<MonitoringPage />)
    await waitFor(() => expect(screen.getByRole('alert')).toBeInTheDocument())
    expect(screen.getByText(/clé d'API/i)).toBeInTheDocument()
    expect(screen.queryByText(/secret interne/)).not.toBeInTheDocument()
  })

  it('refuse une réponse mal formée', async () => {
    mockFetch(200, { rien: 'a voir' })
    render(<MonitoringPage />)
    await waitFor(() => expect(screen.getByRole('alert')).toBeInTheDocument())
  })
})
