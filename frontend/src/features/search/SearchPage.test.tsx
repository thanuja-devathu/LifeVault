import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/feedback/toast'
import type {
  AnswerResponse,
  AppSettings,
  SearchResponse,
  SearchResult,
  SourceLocator,
} from '../../types/api'
import { SearchPage } from './SearchPage'

function source(overrides: Partial<SourceLocator> = {}): SourceLocator {
  return {
    label: 'Page 4',
    page_number: 4,
    sheet_name: null,
    row_start: null,
    row_end: null,
    heading: null,
    paragraph_start: null,
    paragraph_end: null,
    line_start: null,
    line_end: null,
    ocr: false,
    ...overrides,
  }
}

function result(overrides: Partial<SearchResult> = {}): SearchResult {
  return {
    document_id: 'doc-1',
    filename: 'Georgia_Admissions.pdf',
    extension: 'pdf',
    mime_type: 'application/pdf',
    file_size_bytes: 1_800_000,
    created_at: '2026-01-01T00:00:00Z',
    modified_at: '2026-01-20T00:00:00Z',
    chunk_id: 'c1',
    snippet: 'Applicants must demonstrate English proficiency through IELTS or TOEFL.',
    highlight_terms: ['IELTS'],
    source: source(),
    rank: 1,
    score: 0.92,
    score_label: 'Relevance score',
    matches: [],
    collections: [{ id: 'col-1', name: 'University' }],
    ...overrides,
  }
}

function searchResponse(overrides: Partial<SearchResponse> = {}): SearchResponse {
  return {
    query: 'ielts',
    mode: 'hybrid',
    filters: {},
    results: [result()],
    total: 1,
    latency_ms: 42,
    index_version: 'v1',
    facets: { file_types: { pdf: 3, png: 1 } },
    timings: {},
    warnings: [],
    ...overrides,
  }
}

const settings: AppSettings = {
  general: {
    default_search_mode: 'hybrid',
    default_result_limit: 10,
    theme: 'light',
    startup_page: 'home',
    auto_index: true,
    show_preview: true,
    keep_search_history: true,
  },
  indexing: {
    embedding_model_id: 'm',
    chunk_target_tokens: 300,
    chunk_overlap_tokens: 40,
    ocr_enabled: true,
    ocr_languages: 'eng',
    embedding_batch_size: 16,
    ingestion_workers: 2,
    reranker_enabled: false,
    reranker_model_id: 'r',
    max_upload_mb: 50,
  },
  storage: { storage_budget_mb: 2048 },
}

function answerResponse(overrides: Partial<AnswerResponse> = {}): AnswerResponse {
  return {
    answer: 'You need an IELTS score of 7.0 [S1], see also [S2].',
    status: 'answered',
    citations: [
      {
        citation_id: 'S1',
        document_id: 'doc-1',
        filename: 'Georgia_Admissions.pdf',
        source: source(),
        chunk_id: 'c1',
        excerpt: 'Minimum IELTS 7.0 overall band.',
        cited: true,
      },
      {
        citation_id: 'S2',
        document_id: 'doc-2',
        filename: 'Requirements.docx',
        source: source({ label: 'Section: Admissions', page_number: null, paragraph_start: 3 }),
        chunk_id: 'c9',
        excerpt: 'TOEFL iBT 80 is also accepted.',
        cited: true,
      },
    ],
    model: 'llama3.2:3b',
    retrieval: { mode: 'hybrid', latency_ms: 40, candidate_count: 8, index_version: 'v1' },
    generation_latency_ms: 2300,
    warnings: [],
    ...overrides,
  }
}

interface Req {
  path: string
  method: string
  body: Record<string, unknown> | null
  query: URLSearchParams
}
type Reply = { status?: number; body?: unknown } | undefined

function mockApi(handler: (req: Req) => Reply | Promise<Reply>) {
  const calls: Req[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const req: Req = {
      path: url.pathname.replace(/^.*\/api\/v1/, ''),
      method: init?.method ?? 'GET',
      body: init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null,
      query: url.searchParams,
    }
    calls.push(req)
    let reply = await handler(req)
    if (!reply) {
      if (req.path === '/settings') reply = { body: settings }
      else if (req.path === '/collections')
        reply = {
          body: {
            items: [
              {
                id: 'col-1',
                name: 'University',
                description: null,
                file_count: 2,
                created_at: '',
                updated_at: '',
              },
            ],
          },
        }
      else if (req.path === '/search/history') reply = { body: { items: [] } }
      else reply = { status: 404, body: { error: { code: 'NOT_FOUND', message: 'nope' } } }
    }
    const status = reply.status ?? 200
    return new Response(status === 204 ? null : JSON.stringify(reply.body ?? {}), { status })
  })
  vi.stubGlobal('fetch', fetchMock)
  return calls
}

function error(status: number, code: string, message: string): Reply {
  return { status, body: { error: { code, message, request_id: null, details: null } } }
}

function LocationProbe() {
  const location = useLocation()
  return <div data-testid="location">{location.pathname + location.search}</div>
}

function TestDocument() {
  const navigate = useNavigate()
  return <button onClick={() => navigate(-1)}>Back to search</button>
}

function renderSearch(url = '/search?q=ielts') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={[url]}>
          <Routes>
            <Route path="/search" element={<SearchPage />} />
            <Route path="/documents/:id" element={<TestDocument />} />
          </Routes>
          <LocationProbe />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

const searchCalls = (calls: Req[]) =>
  calls.filter((call) => call.path === '/search' && call.method === 'POST')

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn()
})
afterEach(() => vi.unstubAllGlobals())

describe('SearchPage results', () => {
  it('shows a loading skeleton, then results with highlight, score label and source', async () => {
    let release: ((reply: Reply) => void) | null = null
    mockApi((req) =>
      req.path === '/search' ? new Promise<Reply>((resolve) => (release = resolve)) : undefined,
    )
    renderSearch()

    expect(await screen.findByRole('status', { name: 'Loading' })).toBeInTheDocument()
    await waitFor(() => expect(release).not.toBeNull())
    release!({ body: searchResponse() })

    const link = await screen.findByRole('link', { name: 'Georgia_Admissions.pdf' })
    expect(link).toHaveAttribute('href', '/documents/doc-1?page=4&q=ielts&chunk=c1')
    expect(screen.getByText('IELTS', { selector: 'mark' })).toBeInTheDocument()
    const score = screen.getByText(/Relevance score: 0\.920/)
    expect(score).toHaveAttribute('title', expect.stringMatching(/not a probability/i))
    expect(screen.getByRole('link', { name: 'Page 4' })).toBeInTheDocument()
    expect(screen.getByText('University', { selector: 'span' })).toBeInTheDocument()
    expect(screen.getByText(/1 result/).closest('p')).toHaveTextContent('1 result found (42 ms)')
  })

  it('omits the score when the service supplies none', async () => {
    mockApi((req) =>
      req.path === '/search'
        ? { body: searchResponse({ results: [result({ score: null, score_label: null })] }) }
        : undefined,
    )
    renderSearch()
    await screen.findByRole('link', { name: 'Georgia_Admissions.pdf' })
    expect(screen.queryByText(/score/i)).not.toBeInTheDocument()
  })

  it('shows the no-results state', async () => {
    mockApi((req) =>
      req.path === '/search'
        ? { body: searchResponse({ results: [], total: 0, facets: { file_types: {} } }) }
        : undefined,
    )
    renderSearch('/search?q=zzzz')
    expect(await screen.findByText(/No results for/)).toBeInTheDocument()
    expect(screen.getByText(/0 results/)).toBeInTheDocument()
  })

  it('shows an error with retry, and a Settings link when the index is not ready', async () => {
    let fail = true
    mockApi((req) => {
      if (req.path !== '/search') return undefined
      return fail
        ? error(503, 'SEARCH_NOT_READY', 'Embedding model is missing')
        : { body: searchResponse() }
    })
    renderSearch()

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Embedding model is missing')
    expect(screen.getByRole('link', { name: /Settings → Indexing/ })).toHaveAttribute(
      'href',
      '/settings/indexing',
    )

    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('link', { name: 'Georgia_Admissions.pdf' })).toBeInTheDocument()
  })

  it('does not show the Settings link for other errors', async () => {
    mockApi((req) => (req.path === '/search' ? error(500, 'INTERNAL_ERROR', 'Kaboom') : undefined))
    renderSearch()
    expect(await screen.findByRole('alert')).toHaveTextContent('Kaboom')
    expect(screen.queryByRole('link', { name: /Settings → Indexing/ })).not.toBeInTheDocument()
  })

  it('renders backend warnings in a notice', async () => {
    mockApi((req) =>
      req.path === '/search'
        ? {
            body: searchResponse({
              mode: 'keyword',
              warnings: ['Semantic index unavailable; used keyword search.'],
            }),
          }
        : undefined,
    )
    renderSearch()
    expect(
      await screen.findByText('Semantic index unavailable; used keyword search.'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/Showing Keyword results — Hybrid was not available/),
    ).toBeInTheDocument()
  })

  it('expands more matches in a file', async () => {
    mockApi((req) =>
      req.path === '/search'
        ? {
            body: searchResponse({
              results: [
                result({
                  matches: [
                    { chunk_id: 'c1', snippet: 'primary', source: source(), score: null },
                    {
                      chunk_id: 'c2',
                      snippet: 'Another IELTS mention',
                      source: source({ label: 'Page 9', page_number: 9 }),
                      score: null,
                    },
                  ],
                }),
              ],
            }),
          }
        : undefined,
    )
    renderSearch()
    const toggle = await screen.findByRole('button', { name: /More matches in this file/ })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    await userEvent.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    const list = screen.getByRole('list', { name: 'More matches in this file' })
    expect(within(list).getByRole('link', { name: 'Page 9' })).toHaveAttribute(
      'href',
      '/documents/doc-1?page=9&q=ielts&chunk=c2',
    )
  })

  it('loads more results with offset pagination', async () => {
    const calls = mockApi((req) => {
      if (req.path !== '/search') return undefined
      const offset = Number(req.body?.offset ?? 0)
      return {
        body: searchResponse({
          total: 2,
          results:
            offset === 0
              ? [result()]
              : [result({ document_id: 'doc-2', filename: 'Second.pdf', chunk_id: 'c5' })],
        }),
      }
    })
    renderSearch()
    await screen.findByRole('link', { name: 'Georgia_Admissions.pdf' })
    await userEvent.click(screen.getByRole('button', { name: /Load more/ }))
    expect(await screen.findByRole('link', { name: 'Second.pdf' })).toBeInTheDocument()
    expect(searchCalls(calls).map((req) => req.body?.offset)).toEqual([0, 1])
    expect(screen.queryByRole('button', { name: /Load more/ })).not.toBeInTheDocument()
  })
})

describe('SearchPage URL state', () => {
  it('reads filters from the URL and sends them to the API', async () => {
    const calls = mockApi((req) =>
      req.path === '/search' ? { body: searchResponse() } : undefined,
    )
    renderSearch('/search?q=ielts&mode=keyword&type=pdf&collection=col-1&range=7d&sort=newest')
    await screen.findByRole('link', { name: 'Georgia_Admissions.pdf' })

    const body = searchCalls(calls)[0]?.body as Record<string, unknown>
    expect(body.query).toBe('ielts')
    expect(body.mode).toBe('keyword')
    expect(body.sort).toBe('newest')
    expect(body.limit).toBe(10)
    const filters = body.filters as Record<string, unknown>
    expect(filters.file_types).toEqual(['pdf'])
    expect(filters.collection_id).toBe('col-1')
    expect(typeof filters.modified_after).toBe('string')

    expect(screen.getByLabelText('Search query')).toHaveValue('ielts')
    expect(screen.getByLabelText('Search mode')).toHaveValue('keyword')
    expect(screen.getByLabelText('Sort')).toHaveValue('newest')
    expect(screen.getByRole('checkbox', { name: /PDF/ })).toBeChecked()
    expect(screen.getByRole('radio', { name: 'Last 7 days' })).toBeChecked()
  })

  it('uses the default mode from settings and disables reranker when not enabled', async () => {
    const calls = mockApi((req) =>
      req.path === '/search' ? { body: searchResponse() } : undefined,
    )
    renderSearch()
    await screen.findByRole('link', { name: 'Georgia_Admissions.pdf' })
    expect(searchCalls(calls)[0]?.body?.mode).toBe('hybrid')
    expect(screen.getByLabelText('Search mode')).toHaveValue('hybrid')
    expect(screen.getByRole('option', { name: 'Hybrid + Reranker' })).toBeDisabled()
  })

  it('writes submit, filter, sort and mode changes to the URL', async () => {
    mockApi((req) => (req.path === '/search' ? { body: searchResponse() } : undefined))
    renderSearch('/search')
    const user = userEvent.setup()

    expect(await screen.findByText('Search your files')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Search query'), 'visa rules{enter}')
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('q=visa+rules'))

    await screen.findByRole('link', { name: 'Georgia_Admissions.pdf' })
    await user.click(screen.getByRole('checkbox', { name: /PDF/ }))
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('type=pdf'))

    await user.click(screen.getByRole('radio', { name: 'Last 30 days' }))
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('range=30d'))

    await user.selectOptions(screen.getByLabelText('Sort'), 'oldest')
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('sort=oldest'))

    await user.selectOptions(screen.getByLabelText('Search mode'), 'semantic')
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('mode=semantic'))

    await user.selectOptions(screen.getByLabelText('Collection'), 'col-1')
    await waitFor(() =>
      expect(screen.getByTestId('location')).toHaveTextContent('collection=col-1'),
    )
  })

  it('keeps selected file types visible and clears the query with the X button', async () => {
    mockApi((req) =>
      req.path === '/search'
        ? { body: searchResponse({ facets: { file_types: { pdf: 3 } } }) }
        : undefined,
    )
    renderSearch('/search?q=ielts&type=docx')
    await screen.findByRole('link', { name: 'Georgia_Admissions.pdf' })
    expect(screen.getByRole('checkbox', { name: /DOCX/ })).toBeChecked()
    expect(screen.getByRole('checkbox', { name: /PDF/ })).not.toBeChecked()
    expect(screen.getByText('(3)')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Clear search' }))
    expect(screen.getByLabelText('Search query')).toHaveValue('')
    await waitFor(() => expect(screen.getByTestId('location')).not.toHaveTextContent('q=ielts'))
    expect(screen.getByTestId('location')).toHaveTextContent('type=docx')
  })
})

describe('SearchPage history', () => {
  it('lists history when the empty input is focused, picks one and clears history', async () => {
    let items = [
      { id: 1, query: 'passport renewal', created_at: '' },
      { id: 2, query: 'tax return', created_at: '' },
    ]
    const calls = mockApi((req) => {
      if (req.path === '/search/history' && req.method === 'GET') return { body: { items } }
      if (req.path === '/search/history' && req.method === 'DELETE') {
        items = []
        return { status: 204 }
      }
      if (req.path === '/search') return { body: searchResponse({ query: 'tax return' }) }
      return undefined
    })
    renderSearch('/search')
    const user = userEvent.setup()

    await user.click(screen.getByLabelText('Search query'))
    expect(await screen.findByRole('button', { name: 'passport renewal' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Clear history' }))
    await waitFor(() =>
      expect(
        calls.some((call) => call.path === '/search/history' && call.method === 'DELETE'),
      ).toBe(true),
    )
    expect(await screen.findByText('No recent searches.')).toBeInTheDocument()

    items = [{ id: 2, query: 'tax return', created_at: '' }]
    await user.click(screen.getByLabelText('Search query'))
    await user.type(screen.getByLabelText('Search query'), 'a')
    await user.clear(screen.getByLabelText('Search query'))
    await user.click(await screen.findByRole('button', { name: 'tax return' }))
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('q=tax+return'))
  })
})

describe('AI answer panel', () => {
  it('requires a query to ask a question', async () => {
    mockApi(() => undefined)
    renderSearch('/search')
    expect(screen.getByRole('button', { name: 'Ask question' })).toBeDisabled()
  })

  it('shows the answer with clickable citation chips that open the sources tab', async () => {
    let releaseAnswer: ((reply: Reply) => void) | null = null
    const calls = mockApi((req) => {
      if (req.path === '/search') return { body: searchResponse() }
      if (req.path === '/answers') return new Promise<Reply>((resolve) => (releaseAnswer = resolve))
      return undefined
    })
    renderSearch()
    const user = userEvent.setup()
    await screen.findByRole('link', { name: 'Georgia_Admissions.pdf' })

    await user.click(screen.getByRole('button', { name: 'Ask question' }))
    expect(screen.getByText(/Generating an answer/)).toBeInTheDocument()
    await waitFor(() => expect(releaseAnswer).not.toBeNull())
    releaseAnswer!({ body: answerResponse() })

    const panel = await screen.findByRole('region', { name: 'AI answer' })
    expect(await within(panel).findByText(/You need an IELTS score of 7\.0/)).toBeInTheDocument()
    expect(within(panel).getByText('Answered by llama3.2:3b')).toBeInTheDocument()
    expect(within(panel).getByText('Retrieval 40 ms')).toBeInTheDocument()
    expect(within(panel).getByText('Generation 2.30 s')).toBeInTheDocument()
    expect(within(panel).getByRole('tab', { name: 'Sources (2)' })).toBeInTheDocument()

    const answerCall = calls.find((call) => call.path === '/answers')
    expect(answerCall?.body).toMatchObject({ question: 'ielts', mode: 'hybrid' })

    await user.click(within(panel).getByRole('button', { name: 'Show source S2' }))
    expect(within(panel).getByRole('tab', { name: 'Sources (2)' })).toHaveAttribute(
      'aria-selected',
      'true',
    )
    const items = within(panel).getAllByRole('listitem')
    expect(items).toHaveLength(2)
    expect(items[1]).toHaveAttribute('data-active', 'true')
    expect(items[0]).toHaveAttribute('data-active', 'false')
    expect(within(panel).getAllByText('cited')).toHaveLength(2)
    expect(within(panel).getByText('TOEFL iBT 80 is also accepted.')).toBeInTheDocument()
    expect(
      within(panel).getByRole('link', { name: 'View Georgia_Admissions.pdf, Page 4' }),
    ).toHaveAttribute('href', '/documents/doc-1?page=4&q=ielts&chunk=c1')
    expect(within(panel).getByRole('link', { name: /View Requirements\.docx/ })).toHaveAttribute(
      'href',
      '/documents/doc-2?para=3&q=ielts&chunk=c9',
    )

    // file results remain on the page
    expect(screen.getByRole('link', { name: 'Georgia_Admissions.pdf' })).toBeInTheDocument()
  })

  it('states clearly when evidence is insufficient', async () => {
    mockApi((req) => {
      if (req.path === '/search') return { body: searchResponse() }
      if (req.path === '/answers')
        return {
          body: answerResponse({
            answer: null,
            status: 'insufficient_evidence',
            citations: [],
            warnings: ['No passage passed the relevance threshold.'],
          }),
        }
      return undefined
    })
    renderSearch()
    await userEvent.click(screen.getByRole('button', { name: 'Ask question' }))
    expect(await screen.findByText('Not enough evidence')).toBeInTheDocument()
    expect(screen.getByText(/don.t contain enough information/)).toBeInTheDocument()
    expect(screen.getByText('No passage passed the relevance threshold.')).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Sources (0)' })).toBeInTheDocument()
  })

  it.each([
    ['LLM_UNAVAILABLE', /Ollama\) is not running/],
    ['LLM_MODEL_MISSING', /not installed in Ollama/],
    ['LLM_TIMEOUT', /took too long/],
  ])('shows a friendly local-service message for %s', async (code, pattern) => {
    mockApi((req) => {
      if (req.path === '/search') return { body: searchResponse() }
      if (req.path === '/answers') return error(503, code, 'raw backend message')
      return undefined
    })
    renderSearch()
    await userEvent.click(screen.getByRole('button', { name: 'Ask question' }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(pattern)
    expect(within(alert).getByRole('link', { name: /Settings/ })).toHaveAttribute(
      'href',
      '/settings/about',
    )
    // file search stays usable
    expect(await screen.findByRole('link', { name: 'Georgia_Admissions.pdf' })).toBeInTheDocument()
    expect(screen.getByLabelText('Search query')).toBeEnabled()
  })

  it('collapses the answer and restores it without requesting another answer', async () => {
    const calls = mockApi((req) => {
      if (req.path === '/search') return { body: searchResponse() }
      if (req.path === '/answers') return { body: answerResponse() }
      return undefined
    })
    renderSearch()
    await userEvent.click(screen.getByRole('button', { name: 'Ask question' }))
    const panel = within(screen.getByRole('region', { name: 'AI answer' }))
    const answer = await panel.findByText(/You need an IELTS score of 7\.0/)
    await userEvent.click(panel.getByRole('button', { name: 'Hide answer', expanded: true }))
    expect(answer).not.toBeVisible()
    expect(panel.queryByRole('tab', { name: 'Sources (2)' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Georgia_Admissions.pdf' })).toBeVisible()

    await userEvent.click(panel.getByRole('button', { name: 'Show answer', expanded: false }))
    expect(answer).toBeVisible()
    expect(panel.getByRole('tab', { name: 'Sources (2)' })).toBeVisible()
    expect(calls.filter((call) => call.path === '/answers')).toHaveLength(1)
  })

  it('restores the same answer after opening a citation and navigating back', async () => {
    const calls = mockApi((req) => {
      if (req.path === '/search') return { body: searchResponse() }
      if (req.path === '/answers') return { body: answerResponse() }
      return undefined
    })
    renderSearch()
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Ask question' }))
    await screen.findByText(/You need an IELTS score of 7\.0/)
    await user.click(screen.getByRole('button', { name: 'Show source S1' }))
    await user.click(screen.getByRole('link', { name: 'View Georgia_Admissions.pdf, Page 4' }))
    await user.click(screen.getByRole('button', { name: 'Back to search' }))

    expect(await screen.findByText(/You need an IELTS score of 7\.0/)).toBeVisible()
    expect(calls.filter((call) => call.path === '/answers')).toHaveLength(1)

    const search = screen.getByLabelText('Search query')
    await user.clear(search)
    await user.type(search, 'different question{enter}')
    await waitFor(() => expect(screen.queryByRole('region', { name: 'AI answer' })).toBeNull())
  })

  it('keeps an in-flight answer when visiting a document and returning', async () => {
    let releaseAnswer: ((reply: Reply) => void) | null = null
    const calls = mockApi((req) => {
      if (req.path === '/search') return { body: searchResponse() }
      if (req.path === '/answers') return new Promise<Reply>((resolve) => (releaseAnswer = resolve))
      return undefined
    })
    renderSearch()
    const user = userEvent.setup()
    await screen.findByRole('link', { name: 'Georgia_Admissions.pdf' })
    await user.click(screen.getByRole('button', { name: 'Ask question' }))
    await waitFor(() => expect(releaseAnswer).not.toBeNull())
    await user.click(screen.getByRole('link', { name: 'Georgia_Admissions.pdf' }))
    await user.click(screen.getByRole('button', { name: 'Back to search' }))
    expect(screen.getByText(/Generating an answer/)).toBeVisible()
    releaseAnswer!({ body: answerResponse() })
    expect(await screen.findByText(/You need an IELTS score of 7\.0/)).toBeVisible()
    expect(calls.filter((call) => call.path === '/answers')).toHaveLength(1)
  })
})
