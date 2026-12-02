import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, buildQuery, request } from './api-client'

afterEach(() => vi.restoreAllMocks())

describe('buildQuery', () => {
  it('skips empty values and encodes the rest', () => {
    expect(buildQuery({ q: 'a b', page: 2, empty: '', none: undefined, nul: null })).toBe(
      '?q=a+b&page=2',
    )
    expect(buildQuery()).toBe('')
  })
})

describe('request', () => {
  it('parses the error envelope into ApiError', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          error: {
            code: 'LLM_UNAVAILABLE',
            message: 'Ollama down',
            request_id: 'r1',
            details: null,
          },
        }),
        { status: 503 },
      ),
    )
    await expect(request('/answers', { method: 'POST', json: {} })).rejects.toMatchObject({
      name: 'ApiError',
      status: 503,
      code: 'LLM_UNAVAILABLE',
      message: 'Ollama down',
      requestId: 'r1',
    })
  })

  it('handles non-JSON errors and network failures', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(new Response('boom', { status: 500 }))
    await expect(request('/x')).rejects.toBeInstanceOf(ApiError)
    vi.spyOn(globalThis, 'fetch').mockRejectedValueOnce(new TypeError('failed'))
    await expect(request('/x')).rejects.toMatchObject({ code: 'NETWORK_ERROR', status: 0 })
  })

  it('returns undefined for 204 and sends JSON bodies', async () => {
    const spy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(null, { status: 204 }))
    await expect(request('/documents/1', { method: 'DELETE' })).resolves.toBeUndefined()
    await request('/search', { method: 'POST', json: { query: 'x' } })
    const init = spy.mock.calls[1]?.[1]
    expect(init?.body).toBe('{"query":"x"}')
    expect((init?.headers as Record<string, string>)['Content-Type']).toBe('application/json')
  })
})
