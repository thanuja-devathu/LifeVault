import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClientProvider } from '@tanstack/react-query'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppRoutes } from './router'
import { BackendGate } from './gates'
import { Providers, createQueryClient } from './providers'

function mockApi(overrides: Record<string, unknown> = {}) {
  const responses: Record<string, unknown> = {
    '/health': { status: 'ok', database: true, version: '0.1.0', time: '' },
    '/settings': {
      general: { startup_page: 'home', theme: 'light', default_search_mode: 'hybrid' },
      indexing: {},
      storage: {},
    },
    '/dashboard/summary': {
      files_total: 0,
      files_indexed: 0,
      files_failed: 0,
      files_in_progress: 0,
      text_chunks: 0,
      storage_used_bytes: 0,
      storage_budget_bytes: 2147483648,
      index_status: 'empty',
      last_indexed_at: null,
      recent_files: [],
    },
    ...overrides,
  }
  return vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
    const path = new URL(String(input), 'http://localhost').pathname.replace('/api/v1', '')
    const body = responses[path]
    return Promise.resolve(
      body === undefined
        ? new Response('{}', { status: 404 })
        : new Response(JSON.stringify(body), { status: 200 }),
    )
  })
}

afterEach(() => vi.restoreAllMocks())

describe('App shell', () => {
  it('shows the sidebar items in the specified order', async () => {
    mockApi()
    render(
      <Providers client={createQueryClient()}>
        <MemoryRouter>
          <AppRoutes />
        </MemoryRouter>
      </Providers>,
    )
    const nav = await screen.findByRole('navigation', { name: 'Main' })
    const labels = within(nav)
      .getAllByRole('link')
      .map((anchor) => anchor.textContent)
    expect(labels).toEqual(['Home', 'Search', 'My Files', 'Collections', 'Analytics', 'Settings'])
  })

  it('shows a retry screen when the backend is unreachable', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('down'))
    render(
      <QueryClientProvider client={createQueryClient()}>
        <BackendGate>
          <div>app</div>
        </BackendGate>
      </QueryClientProvider>,
    )
    expect(await screen.findByRole('button', { name: 'Retry' })).toBeInTheDocument()
    expect(screen.queryByText('app')).not.toBeInTheDocument()
  })
})
