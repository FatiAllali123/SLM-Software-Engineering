import { afterEach, describe, expect, it, vi } from 'vitest'
import { analyze, decideApproval } from './client'

describe('client API (jamais de throw, toujours une enveloppe)', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it("renvoie une enveloppe NETWORK_ERROR si fetch échoue (serveur injoignable ou CORS)", async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.reject(new TypeError('Failed to fetch'))),
    )

    const envelope = await analyze({ code: 'print(1)', language: 'python', mode: 'single_agent' })

    expect(envelope.status).toBe('error')
    expect(envelope.error?.code).toBe('NETWORK_ERROR')
    expect(envelope.result).toBeNull()
  })

  it('tolère une erreur FastAPI hors enveloppe ({"detail": "..."}) sur une décision', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        Promise.resolve(
          new Response(JSON.stringify({ detail: 'Not Found' }), {
            status: 404,
            headers: { 'Content-Type': 'application/json' },
          }),
        ),
      ),
    )

    const envelope = await decideApproval('/approvals/req-1', true, 'devops')

    expect(envelope.error?.code).toBe('APPROVAL_NOT_FOUND')
  })

  it('transmet une enveloppe valide telle quelle', async () => {
    const payload = {
      request_id: 'req-ok',
      status: 'ok',
      task: 'analyze',
      result: { issues: [], summary: 'ok' },
      metrics: null,
      error: null,
    }
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(new Response(JSON.stringify(payload), { status: 200 }))),
    )

    const envelope = await analyze({ code: 'print(1)', language: 'python', mode: 'single_agent' })
    expect(envelope).toEqual(payload)
  })

  it.each([
    [401, 'UNAUTHORIZED'],
    [410, 'APPROVAL_EXPIRED'],
    [429, 'RATE_LIMITED'],
  ])('traduit le statut HTTP %i hors enveloppe en code %s', async (status, code) => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(new Response('{"detail":"x"}', { status, headers: { 'Content-Type': 'application/json' } }))),
    )
    const envelope = await analyze({ code: 'print(1)', language: 'python', mode: 'single_agent' })
    expect(envelope.error?.code).toBe(code)
  })
})
