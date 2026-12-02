import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/feedback/toast'
import type { AnalyticsOverview, AppSettings, EvalDataset, EvalRun } from '../../types/api'
import { AnalyticsPage } from './AnalyticsPage'
import { makeRun, method } from './test-fixtures'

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

const overview: AnalyticsOverview = {
  documents: 42,
  chunks: 1234,
  storage_used_bytes: 1048576,
  file_type_counts: { pdf: 40 },
  index: {
    version: 'v7',
    embedding_model_id: 'BAAI/bge-small-en-v1.5',
    dimension: 384,
    vector_count: 1234,
    index_type: 'flat',
  },
  dataset_count: 0,
  run_count: 0,
  latest_run: null,
}

const settings = (reranker: boolean) =>
  ({
    general: {},
    indexing: { reranker_enabled: reranker },
    storage: { storage_budget_mb: 1024 },
  }) as unknown as AppSettings

const dataset: EvalDataset = {
  id: 'ds-1',
  name: 'My corpus v1',
  description: null,
  created_at: '2026-01-31T10:00:00Z',
  query_count: 25,
}

interface Fixture {
  datasets: EvalDataset[]
  runs: EvalRun[]
  reranker?: boolean
  handler?: (call: Call) => Response | undefined
}

function setup({ datasets, runs, reranker = false, handler }: Fixture) {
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
      if (call.method === 'GET') {
        if (call.path === '/analytics/overview')
          return json(200, { ...overview, dataset_count: datasets.length })
        if (call.path === '/evaluations/datasets') return json(200, { items: datasets })
        if (call.path === '/evaluations/runs') return json(200, { items: runs })
        if (call.path === '/settings') return json(200, settings(reranker))
      }
      return json(404, { error: { code: 'NOT_FOUND', message: 'nope' } })
    }),
  )
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ToastProvider>
          <AnalyticsPage />
        </ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return calls
}

class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}

describe('AnalyticsPage', () => {
  beforeEach(() => vi.stubGlobal('ResizeObserver', ResizeObserverStub))
  afterEach(() => vi.unstubAllGlobals())

  it('shows an empty state with index stats and no metrics when no dataset exists', async () => {
    setup({ datasets: [], runs: [] })
    expect(await screen.findByText('No evaluation dataset yet')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Retrieval Evaluation' })).toBeInTheDocument()
    expect(screen.getByText(/computed from a labelled evaluation set/i)).toBeInTheDocument()
    expect(await screen.findByText('1,234')).toBeInTheDocument()
    expect(screen.getByText('BAAI/bge-small-en-v1.5')).toBeInTheDocument()
    expect(screen.getByText('384')).toBeInTheDocument()
    expect(
      within(screen.getByRole('region', { name: 'Datasets' })).getByText('0 total'),
    ).toBeVisible()
    expect(screen.queryByText(/Precision@/)).not.toBeInTheDocument()
    expect(screen.queryByText('Key takeaways')).not.toBeInTheDocument()
  })

  it('renders KPIs, table, config and takeaways from the real run', async () => {
    const run = makeRun([
      method('keyword', { precision_at_k: 0.4, mrr: 0.5, latency_mean_ms: 10 }),
      method('hybrid', {
        precision_at_k: 0.81,
        recall_at_k: 0.77,
        mrr: 0.93,
        latency_mean_ms: 420,
      }),
    ])
    const user = userEvent.setup()
    setup({ datasets: [dataset], runs: [run] })
    expect(await screen.findByTestId('kpi-precision')).toHaveTextContent('0.81')
    expect(screen.getByTestId('kpi-recall')).toHaveTextContent('0.77')
    expect(screen.getByTestId('kpi-mrr')).toHaveTextContent('0.93')
    expect(screen.getByTestId('kpi-latency')).toHaveTextContent('420 ms')
    expect(screen.getByText('Key takeaways')).toBeInTheDocument()
    expect(screen.getByText(/Hybrid has the highest MRR \(0\.93\)/)).toBeInTheDocument()
    expect(screen.getByText('BAAI/bge-small-en-v1.5', { selector: 'dd' })).toBeInTheDocument()
    expect(screen.getByText('Linux x86_64')).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: 'NDCG@5' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Keyword' }))
    expect(screen.getByTestId('kpi-precision')).toHaveTextContent('0.40')
    expect(screen.getByTestId('kpi-latency')).toHaveTextContent('10 ms')
  })

  it('shows Viewing as non-interactive status for the current run only', async () => {
    const newest = makeRun([method('hybrid', { mrr: 0.9 })])
    const older = makeRun([method('hybrid', { mrr: 0.7 })], {
      id: 'run-2',
      dataset_name: 'Older corpus',
      created_at: '2026-01-30T10:00:00Z',
    })
    setup({ datasets: [dataset], runs: [newest, older] })

    const currentRow = within(await screen.findByRole('row', { name: /My corpus v1.*Viewing/ }))
    const olderRow = within(screen.getByRole('row', { name: /Older corpus/ }))
    expect(currentRow.getByText('Viewing')).toHaveAttribute('aria-current', 'true')
    expect(currentRow.queryByRole('button')).not.toBeInTheDocument()

    await userEvent.click(olderRow.getByRole('button', { name: /View run of Older corpus/ }))

    expect(screen.getByTestId('kpi-mrr')).toHaveTextContent('0.70')
    expect(olderRow.getByText('Viewing')).toHaveAttribute('aria-current', 'true')
    expect(olderRow.queryByRole('button')).not.toBeInTheDocument()
    expect(currentRow.getByRole('button', { name: /View run of My corpus v1/ })).toBeEnabled()
  })

  it('only enables the reranker method when it is enabled in settings', async () => {
    setup({ datasets: [dataset], runs: [], reranker: false })
    const box = await screen.findByRole('checkbox', { name: /Hybrid \+ Reranker/ })
    expect(box).toBeDisabled()
    expect(screen.getByRole('checkbox', { name: 'Hybrid' })).toBeChecked()
    expect(screen.getByText('No evaluation runs yet')).toBeInTheDocument()
  })

  it('filters the dataset list without changing the total or selection, then runs the chosen dataset', async () => {
    const user = userEvent.setup()
    const run = makeRun([method('hybrid')])
    const second = { ...dataset, id: 'ds-2', name: 'Another corpus' }
    const calls = setup({
      datasets: [dataset, second],
      runs: [],
      handler: (call) => (call.method === 'POST' ? json(200, run) : undefined),
    })
    const list = within(await screen.findByRole('region', { name: 'Datasets' }))
    const search = list.getByRole('searchbox', { name: 'Search datasets by name' })
    expect(list.getByText('2 total')).toBeVisible()
    await user.type(search, ' ANOTHER ')
    expect(list.queryByRole('radio', { name: /My corpus/ })).not.toBeInTheDocument()
    expect(list.getByText('2 total')).toBeVisible()
    expect(screen.getByText('Selected dataset').parentElement).toHaveTextContent('My corpus v1')
    await user.click(list.getByRole('radio', { name: /Another corpus/ }))
    await user.clear(search)
    await user.type(search, 'no match')
    expect(list.getByRole('status')).toHaveTextContent('No datasets match your search.')
    await user.clear(search)
    expect(list.getByRole('radio', { name: /Another corpus/ })).toBeChecked()
    expect(screen.queryByRole('combobox', { name: 'Dataset' })).not.toBeInTheDocument()
    expect(screen.getByText('Selected dataset').parentElement).toHaveTextContent('Another corpus')
    await user.click(await screen.findByRole('button', { name: 'Run evaluation' }))
    await waitFor(() => expect(calls.some((call) => call.method === 'POST')).toBe(true))
    const post = calls.find((call) => call.method === 'POST')
    expect(post?.path).toBe('/evaluations/runs')
    expect(post?.body).toEqual({
      dataset_id: 'ds-2',
      k: 5,
      methods: ['keyword', 'semantic', 'hybrid'],
    })
  })

  it('downloads the full dataset in the import JSON format without changing the selection', async () => {
    const second = { ...dataset, id: 'ds-2', name: 'Another corpus' }
    const query = {
      query: 'sunset',
      category: 'scenery',
      notes: 'Look for warm colors',
      filters: { file_types: ['jpg'] },
      relevant_document_ids: ['doc-1'],
      relevant_filenames: ['sunset_scene.jpg'],
      relevant_chunk_ids: ['chunk-1'],
    }
    let downloadBlob: Blob | undefined
    let filename: string | undefined
    vi.stubGlobal(
      'URL',
      class extends URL {
        static createObjectURL(blob: Blob) {
          downloadBlob = blob
          return 'blob:dataset'
        }
        static revokeObjectURL() {}
      },
    )
    const anchor = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      filename = this.download
    })
    try {
      setup({
        datasets: [dataset, second],
        runs: [],
        handler: (call) =>
          call.path === '/evaluations/datasets/ds-2'
            ? json(200, { ...second, queries: [{ ...query, id: 'stored-query-1' }] })
            : undefined,
      })
      await userEvent.click(
        await screen.findByRole('button', { name: 'Download dataset Another corpus as JSON' }),
      )
      await waitFor(() => expect(filename).toBe('Another-corpus.json'))
      expect(downloadBlob?.type).toBe('application/json')
      expect(JSON.parse(await downloadBlob!.text())).toEqual({
        name: second.name,
        description: second.description,
        queries: [query],
      })
      expect(screen.getByRole('radio', { name: /My corpus v1/ })).toBeChecked()
    } finally {
      anchor.mockRestore()
    }
  })

  it('views saved queries, validates edits, and refreshes the same dataset after saving', async () => {
    const user = userEvent.setup()
    const datasets = [dataset]
    let detail = {
      ...dataset,
      queries: [
        {
          id: 'query-1',
          query: 'Find the mountain photos',
          category: null,
          notes: null,
          filters: { file_types: ['jpg'] },
          relevant_document_ids: ['doc-1'],
          relevant_filenames: ['sunset_scene.jpg'],
          relevant_chunk_ids: [],
        },
      ],
    }
    const calls = setup({
      datasets,
      runs: [],
      handler: (call) => {
        if (call.path !== '/evaluations/datasets/ds-1') return undefined
        if (call.method === 'PUT') {
          detail = { ...detail, name: 'Updated corpus' }
          datasets[0] = detail
        }
        return json(200, detail)
      },
    })
    await user.click(await screen.findByRole('button', { name: 'View dataset My corpus v1' }))
    const view = within(await screen.findByRole('dialog', { name: 'Dataset details' }))
    expect(await view.findByText('Find the mountain photos')).toBeInTheDocument()
    await user.click(view.getByRole('button', { name: 'Edit JSON' }))
    const editor = within(screen.getByRole('dialog', { name: 'Edit dataset' }))
    const field = editor.getByRole<HTMLTextAreaElement>('textbox', { name: 'Dataset JSON' })
    const draft = field.value.replace('My corpus v1', 'Updated corpus')
    await user.clear(field)
    await user.click(editor.getByRole('button', { name: 'Save changes' }))
    expect(editor.getByRole('alert')).toHaveTextContent('Paste dataset JSON')
    expect(calls.some((call) => call.method === 'PUT')).toBe(false)
    await user.click(field)
    await user.paste(draft)
    await user.click(editor.getByRole('button', { name: 'Save changes' }))
    expect(await view.findByRole('heading', { name: 'Updated corpus' })).toBeVisible()
    expect(screen.getByRole('radio', { name: /Updated corpus/ })).toBeChecked()
    expect(calls.find((call) => call.method === 'PUT')?.body).toMatchObject({
      name: 'Updated corpus',
      queries: [
        {
          filters: { file_types: ['jpg'] },
          relevant_document_ids: ['doc-1'],
          relevant_filenames: ['sunset_scene.jpg'],
        },
      ],
    })
  })

  it('shows client validation and server 422 errors inline in the dataset dialog', async () => {
    const user = userEvent.setup()
    const calls = setup({
      datasets: [],
      runs: [],
      handler: (call) =>
        call.method === 'POST'
          ? json(422, {
              error: {
                code: 'VALIDATION_ERROR',
                message: 'Unknown filenames: missing.pdf',
                details: null,
              },
            })
          : undefined,
    })
    await user.click(await screen.findByRole('button', { name: '+ New dataset' }))
    const dialog = await screen.findByRole('dialog', { name: 'New dataset' })
    await user.click(within(dialog).getByRole('button', { name: 'Create dataset' }))
    expect(await within(dialog).findByText(/Paste dataset JSON/)).toBeInTheDocument()
    expect(calls.some((call) => call.method === 'POST')).toBe(false)

    await user.click(within(dialog).getByRole('button', { name: 'Build manually' }))
    await user.type(within(dialog).getByLabelText('Dataset name'), 'Set')
    await user.type(within(dialog).getByLabelText('Query 1'), 'ielts score')
    await user.type(within(dialog).getByLabelText('Relevant filenames 1'), 'missing.pdf')
    await user.click(within(dialog).getByRole('button', { name: 'Create dataset' }))
    expect(await within(dialog).findByText('Unknown filenames: missing.pdf')).toBeInTheDocument()
    const post = calls.find((call) => call.method === 'POST')
    expect(post?.body).toEqual({
      name: 'Set',
      queries: [{ query: 'ielts score', relevant_filenames: ['missing.pdf'] }],
    })
  })
})
