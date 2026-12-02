import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/feedback/toast'
import type { DashboardSummary, DocumentOut } from '../../types/api'
import { HomePage } from './HomePage'

function doc(overrides: Partial<DocumentOut> = {}): DocumentOut {
  return {
    id: 'doc-1',
    original_filename: 'Admissions.pdf',
    extension: 'pdf',
    mime_type: 'application/pdf',
    file_size_bytes: 1_800_000,
    sha256: 'x',
    created_at: new Date(Date.now() - 2 * 86_400_000).toISOString(),
    modified_at: new Date().toISOString(),
    indexed_at: new Date().toISOString(),
    status: 'indexed',
    page_count: 3,
    language: 'en',
    category: null,
    summary: null,
    summary_source: null,
    keywords: [],
    error_code: null,
    error_message: null,
    chunk_count: 4,
    ocr_used: false,
    warnings: [],
    collections: [],
    job_id: null,
    can_preview_native: true,
    ...overrides,
  }
}

function summary(overrides: Partial<DashboardSummary> = {}): DashboardSummary {
  return {
    files_total: 2,
    files_indexed: 482,
    files_failed: 0,
    files_in_progress: 0,
    text_chunks: 1200,
    storage_used_bytes: 482 * 1024 * 1024,
    storage_budget_bytes: 2 * 1024 ** 3,
    index_status: 'idle',
    last_indexed_at: new Date(Date.now() - 3 * 3_600_000).toISOString(),
    recent_files: [doc(), doc({ id: 'doc-2', original_filename: 'Notes.txt', extension: 'txt' })],
    ...overrides,
  }
}

function mockSummary(status: number, body: unknown, history: string[] = []) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL) => {
      if (new URL(String(input)).pathname.endsWith('/search/history')) {
        return new Response(
          JSON.stringify({ items: history.map((query, id) => ({ id, query, created_at: '' })) }),
        )
      }
      return new Response(JSON.stringify(body), { status })
    }),
  )
}

function SearchProbe() {
  const location = useLocation()
  return <div data-testid="location">{location.pathname + location.search}</div>
}

function renderHome() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={['/']}>
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="*" element={<SearchProbe />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('HomePage', () => {
  it('shows summary cards and recent files from the API', async () => {
    mockSummary(200, summary())
    renderHome()

    expect(screen.getByRole('heading', { name: 'Welcome to LifeVault' })).toBeInTheDocument()
    expect(screen.getByRole('status', { name: 'Loading summary' })).toBeInTheDocument()

    expect(await screen.findByText('482')).toBeInTheDocument()
    expect(screen.getByText('Files Indexed')).toBeInTheDocument()
    expect(screen.getByText('1,200')).toBeInTheDocument()
    expect(screen.getByText('482 MB')).toBeInTheDocument()
    expect(screen.getByText('Up to date')).toBeInTheDocument()
    expect(screen.getByText(/Last indexed 3 hr ago/)).toBeInTheDocument()

    expect(screen.getByText('Admissions.pdf')).toBeInTheDocument()
    expect(screen.getAllByText('Indexed').length).toBeGreaterThan(0)
    expect(screen.getByRole('link', { name: 'Open Admissions.pdf' })).toHaveAttribute(
      'href',
      '/documents/doc-1',
    )
    expect(screen.getByRole('link', { name: /View All/ })).toHaveAttribute('href', '/files')
  })

  it('shows an empty state with an upload action when there are no files', async () => {
    mockSummary(
      200,
      summary({
        files_indexed: 0,
        text_chunks: 0,
        storage_used_bytes: 0,
        index_status: 'empty',
        last_indexed_at: null,
        recent_files: [],
      }),
    )
    renderHome()

    expect(await screen.findByText('Add your first files')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Upload files' })).toHaveAttribute(
      'href',
      '/files/upload',
    )
    expect(screen.queryByRole('link', { name: /View All/ })).not.toBeInTheDocument()
    expect(screen.getByText('No files yet')).toBeInTheDocument()
  })

  it('opens storage settings from the storage card', async () => {
    mockSummary(200, summary())
    renderHome()

    await userEvent.click(await screen.findByRole('link', { name: 'Open storage settings' }))
    expect(await screen.findByTestId('location')).toHaveTextContent('/settings/storage')
  })

  it('shows an error state and retries', async () => {
    mockSummary(500, { error: { code: 'INTERNAL_ERROR', message: 'Boom' } })
    renderHome()

    expect(await screen.findByRole('alert')).toHaveTextContent('Boom')

    mockSummary(200, summary())
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Files Indexed')).toBeInTheDocument()
  })

  it('navigates to the search page with the query', async () => {
    mockSummary(200, summary())
    renderHome()

    const button = screen.getByRole('button', { name: 'Search' })
    expect(button).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Search your files'), 'ielts score{enter}')

    await waitFor(() =>
      expect(screen.getByTestId('location')).toHaveTextContent('/search?q=ielts+score'),
    )
  })

  it('uses LifeVault search history on Home and opens a selected query', async () => {
    mockSummary(200, summary(), ['phd'])
    renderHome()

    const input = screen.getByLabelText('Search your files')
    expect(input).toHaveAttribute('autocomplete', 'off')
    await userEvent.click(input)
    expect(await screen.findByRole('region', { name: 'Recent searches' })).toBeVisible()
    await userEvent.click(await screen.findByRole('button', { name: 'phd' }))

    expect(await screen.findByTestId('location')).toHaveTextContent('/search?q=phd')
  })
})
