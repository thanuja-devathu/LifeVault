import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/feedback/toast'
import type { Collection } from '../../types/api'
import { CollectionsPage } from './CollectionsPage'

interface Call {
  method: string
  path: string
  body: unknown
}

function json(status: number, body: unknown): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

const collection = (over: Partial<Collection> = {}): Collection => ({
  id: 'c1',
  name: 'Thesis',
  description: 'Research papers',
  file_count: 3,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  ...over,
})

function setup(list: Collection[], handler?: (call: Call) => Response | undefined) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input))
      const call: Call = {
        method: init?.method ?? 'GET',
        path: url.pathname.replace('/api/v1', ''),
        body: typeof init?.body === 'string' ? (JSON.parse(init.body) as unknown) : undefined,
      }
      calls.push(call)
      const custom = handler?.(call)
      if (custom) return custom
      if (call.method === 'GET' && call.path === '/collections') return json(200, { items: list })
      return json(404, { error: { code: 'NOT_FOUND', message: 'nope' } })
    }),
  )
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ToastProvider>
          <CollectionsPage />
        </ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return calls
}

describe('CollectionsPage', () => {
  beforeEach(() => vi.unstubAllGlobals())
  afterEach(() => vi.unstubAllGlobals())

  it('shows suggestion chips that only prefill the dialog and never create anything', async () => {
    const user = userEvent.setup()
    const calls = setup([])
    expect(await screen.findByText('No collections yet')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Travel' }))
    const dialog = await screen.findByRole('dialog', { name: 'New collection' })
    expect(within(dialog).getByLabelText('Name')).toHaveValue('Travel')
    expect(calls.filter((call) => call.method !== 'GET')).toEqual([])
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    expect(calls.filter((call) => call.method !== 'GET')).toEqual([])
  })

  it('renders real file counts', async () => {
    setup([collection({ file_count: 24 }), collection({ id: 'c2', name: 'Solo', file_count: 1 })])
    expect(await screen.findByText('24 files')).toBeInTheDocument()
    expect(screen.getByText('1 file')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'View files in Thesis' })).toHaveAttribute(
      'href',
      '/files?collection=c1',
    )
  })

  it('shows a 409 conflict inline in the create dialog', async () => {
    const user = userEvent.setup()
    setup([], (call) =>
      call.method === 'POST'
        ? json(409, { error: { code: 'CONFLICT', message: 'A collection named Work exists' } })
        : undefined,
    )
    await user.click(await screen.findByRole('button', { name: '+ New Collection' }))
    const dialog = await screen.findByRole('dialog', { name: 'New collection' })
    await user.type(within(dialog).getByLabelText('Name'), 'Work')
    await user.click(within(dialog).getByRole('button', { name: 'Create collection' }))
    expect(await within(dialog).findByText('A collection named Work exists')).toBeInTheDocument()
    expect(screen.getByRole('dialog', { name: 'New collection' })).toBeInTheDocument()
  })

  it('explains that files are kept when deleting and calls DELETE on confirm', async () => {
    const user = userEvent.setup()
    const calls = setup([collection()], (call) =>
      call.method === 'DELETE' ? json(204, null) : undefined,
    )
    await user.click(await screen.findByRole('button', { name: 'Actions for Thesis' }))
    await user.click(screen.getByRole('menuitem', { name: 'Delete' }))
    const dialog = await screen.findByRole('dialog', { name: 'Delete collection' })
    expect(dialog).toHaveTextContent(/files will not be deleted/i)
    await user.click(within(dialog).getByRole('button', { name: 'Delete collection' }))
    await waitFor(() =>
      expect(
        calls.some((call) => call.method === 'DELETE' && call.path === '/collections/c1'),
      ).toBe(true),
    )
  })
})
