import { afterEach, describe, expect, it, vi } from 'vitest'
import { documentsApi } from './index'

afterEach(() => vi.restoreAllMocks())

describe('documentsApi.rename', () => {
  it('PATCHes the display name and returns the updated document', async () => {
    const updated = { id: 'd1', original_filename: 'New name.pdf' }
    const spy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(new Response(JSON.stringify(updated), { status: 200 }))

    await expect(documentsApi.rename('d1', 'New name.pdf')).resolves.toEqual(updated)

    const [url, init] = spy.mock.calls[0] ?? []
    expect(String(url)).toMatch(/\/documents\/d1$/)
    expect(init?.method).toBe('PATCH')
    expect(JSON.parse(String(init?.body))).toEqual({ display_name: 'New name.pdf' })
  })

  it('surfaces the server validation message', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          error: { code: 'VALIDATION_ERROR', message: 'Extension must stay .pdf' },
        }),
        { status: 422 },
      ),
    )
    await expect(documentsApi.rename('d1', 'x.txt')).rejects.toMatchObject({
      status: 422,
      code: 'VALIDATION_ERROR',
      message: 'Extension must stay .pdf',
    })
  })
})
