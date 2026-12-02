import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/feedback/toast'
import type {
  AboutInfo,
  AppSettings,
  DependencyHealth,
  SettingsPatch,
  StorageInfo,
} from '../../types/api'
import { SettingsPage } from './SettingsPage'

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

const baseSettings = (): AppSettings => ({
  general: {
    default_search_mode: 'hybrid',
    default_result_limit: 10,
    theme: 'system',
    startup_page: 'home',
    auto_index: true,
    show_preview: true,
    keep_search_history: true,
  },
  indexing: {
    embedding_model_id: 'BAAI/bge-small-en-v1.5',
    chunk_target_tokens: 400,
    chunk_overlap_tokens: 60,
    ocr_enabled: true,
    ocr_languages: 'eng',
    embedding_batch_size: 32,
    ingestion_workers: 2,
    reranker_enabled: false,
    reranker_model_id: 'BAAI/bge-reranker-base',
    max_upload_mb: 50,
  },
  storage: { storage_budget_mb: 2048 },
})

const storage: StorageInfo = {
  data_dir: '/home/me/Scalable_Systems/D2/lifevault/data',
  uploads_bytes: 5 * 1024 * 1024,
  database_bytes: 1024 * 1024,
  index_bytes: 2 * 1024 * 1024,
  models_bytes: 100 * 1024 * 1024,
  logs_bytes: 2048,
  total_bytes: 108 * 1024 * 1024,
  storage_budget_bytes: 2048 * 1024 * 1024,
  disk_free_bytes: 50 * 1024 * 1024 * 1024,
  log_dir: '/home/me/.lifevault/logs',
  log_file: 'lifevault.log',
  log_level: 'INFO',
  log_max_bytes: 5 * 1024 * 1024,
  log_backup_count: 3,
  backup_guidance: 'Copy the data directory while the app is stopped.',
}

const about: AboutInfo = {
  app_name: 'LifeVault',
  version: '1.2.3',
  python_version: '3.12.1',
  platform: 'Linux',
  sqlite_version: '3.45.0',
  embedding_model_id: 'BAAI/bge-small-en-v1.5',
  ollama_base_url: 'http://127.0.0.1:11434',
  ollama_model: 'llama3.2:3b',
  licenses: [{ name: 'React', license: 'MIT', url: 'https://react.dev' }],
}

const healthMissingOllama: DependencyHealth = {
  search_ready: true,
  qa_ready: false,
  components: {
    database: { status: 'ok', detail: null, extra: {} },
    fts5: { status: 'ok', detail: null, extra: {} },
    faiss: { status: 'ok', detail: null, extra: {} },
    embedding_model: {
      status: 'ok',
      detail: null,
      extra: { model_id: 'BAAI/bge-small-en-v1.5', dimension: 384, cached: true },
    },
    reranker: { status: 'disabled', detail: 'Reranker is turned off', extra: {} },
    ocr: { status: 'error', detail: 'tesseract not found', extra: {} },
    ollama: {
      status: 'error',
      detail: 'Cannot connect to Ollama',
      extra: {
        base_url: 'http://127.0.0.1:11434',
        model: 'llama3.2:3b',
        model_installed: false,
        installed_models: [],
      },
    },
  },
}

interface Options {
  path?: string
  health?: DependencyHealth
  patchResponse?: (patch: SettingsPatch, current: AppSettings) => Response | undefined
  rebuildQueued?: number
  backup?: () => Response
}

function setup(options: Options = {}) {
  let current = baseSettings()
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
      if (call.method === 'GET') {
        if (call.path === '/settings') return json(200, current)
        if (call.path === '/settings/storage') return json(200, storage)
        if (call.path === '/settings/backup' && options.backup) return options.backup()
        if (call.path === '/settings/about') return json(200, about)
        if (call.path === '/health/dependencies') {
          return json(200, options.health ?? healthMissingOllama)
        }
      }
      if (call.method === 'PATCH' && call.path === '/settings') {
        const patch = call.body as SettingsPatch
        const custom = options.patchResponse?.(patch, current)
        if (custom) return custom
        current = {
          general: { ...current.general, ...patch.general },
          indexing: { ...current.indexing, ...patch.indexing },
          storage: { ...current.storage, ...patch.storage },
        }
        const reindex = Boolean(
          patch.indexing &&
          ('embedding_model_id' in patch.indexing ||
            'chunk_target_tokens' in patch.indexing ||
            'chunk_overlap_tokens' in patch.indexing),
        )
        return json(200, {
          settings: current,
          reindex_required: reindex,
          warnings: reindex ? ['Model BAAI/new is not cached. Run: hf download BAAI/new'] : [],
        })
      }
      if (call.method === 'POST' && call.path === '/index/rebuild') {
        return json(200, { queued: options.rebuildQueued ?? 3 })
      }
      return json(404, { error: { code: 'NOT_FOUND', message: 'nope' } })
    }),
  )
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[options.path ?? '/settings']}>
        <ToastProvider>
          <Routes>
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/settings/:section" element={<SettingsPage />} />
          </Routes>
        </ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return calls
}

const patches = (calls: Call[]) => calls.filter((call) => call.method === 'PATCH')

describe('SettingsPage navigation', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('shows the four sub-navigation links and defaults to General', async () => {
    setup()
    const nav = screen.getByRole('navigation', { name: 'Settings sections' })
    expect(
      within(nav)
        .getAllByRole('link')
        .map((label) => label.textContent),
    ).toEqual(['General', 'Indexing', 'Storage', 'About'])
    expect(await screen.findByRole('switch', { name: 'Auto-index new files' })).toBeInTheDocument()
    expect(within(nav).getByRole('link', { name: 'General' })).toHaveAttribute(
      'aria-current',
      'page',
    )
  })
})

describe('General settings', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('renders switches reflecting saved values and patches on toggle', async () => {
    const user = userEvent.setup()
    const calls = setup()
    const auto = await screen.findByRole('switch', { name: 'Auto-index new files' })
    expect(auto).toHaveAttribute('aria-checked', 'true')
    expect(
      screen.getByText('Automatically process and index files after upload.'),
    ).toBeInTheDocument()
    await user.click(auto)
    await waitFor(() => expect(patches(calls)).toHaveLength(1))
    expect(patches(calls)[0]?.body).toEqual({ general: { auto_index: false } })
    expect(await screen.findByText('Settings saved')).toBeInTheDocument()
    await waitFor(() =>
      expect(screen.getByRole('switch', { name: 'Auto-index new files' })).toHaveAttribute(
        'aria-checked',
        'false',
      ),
    )
  })

  it('is keyboard operable and saves selects', async () => {
    const user = userEvent.setup()
    const calls = setup()
    const history = await screen.findByRole('switch', { name: 'Keep search history' })
    history.focus()
    await user.keyboard(' ')
    await waitFor(() => expect(patches(calls)).toHaveLength(1))
    expect(patches(calls)[0]?.body).toEqual({ general: { keep_search_history: false } })
    await user.selectOptions(screen.getByLabelText('Theme'), 'dark')
    await waitFor(() => expect(patches(calls)).toHaveLength(2))
    expect(patches(calls)[1]?.body).toEqual({ general: { theme: 'dark' } })
  })
})

describe('Indexing settings', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('validates overlap and ranges without calling the API', async () => {
    const user = userEvent.setup()
    const calls = setup({ path: '/settings/indexing' })
    const chunk = await screen.findByLabelText('Chunk target size (tokens)')
    await user.clear(chunk)
    await user.type(chunk, '100')
    const overlap = screen.getByLabelText('Chunk overlap (tokens)')
    await user.clear(overlap)
    await user.type(overlap, '150')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    expect(
      await screen.findByText('Overlap must be smaller than the chunk size.'),
    ).toBeInTheDocument()
    expect(patches(calls)).toHaveLength(0)

    const workers = screen.getByLabelText(/Worker count/)
    await user.clear(workers)
    await user.type(workers, '99')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    expect(
      await screen.findByText(/Worker count must be a whole number between 1 and 16/),
    ).toBeInTheDocument()
    expect(patches(calls)).toHaveLength(0)
  })

  it('saves non-model changes directly and notes the restart for workers', async () => {
    const user = userEvent.setup()
    const calls = setup({ path: '/settings/indexing' })
    expect(await screen.findByText('Takes effect after the backend restarts.')).toBeInTheDocument()
    const batch = screen.getByLabelText('Embedding batch size')
    await user.clear(batch)
    await user.type(batch, '64')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    await waitFor(() => expect(patches(calls)).toHaveLength(1))
    expect(patches(calls)[0]?.body).toEqual({ indexing: { embedding_batch_size: 64 } })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  async function changeModel(user: ReturnType<typeof userEvent.setup>) {
    const model = await screen.findByLabelText('Embedding model ID')
    await user.clear(model)
    await user.type(model, 'BAAI/new')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    return screen.findByRole('dialog', { name: 'Re-index required' })
  }

  it('warns before saving a model change and lets the user cancel', async () => {
    const user = userEvent.setup()
    const calls = setup({ path: '/settings/indexing' })
    const dialog = await changeModel(user)
    expect(dialog).toHaveTextContent(/all files must be re-indexed/i)
    expect(within(dialog).getByRole('button', { name: 'Save & re-index all' })).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Save only' })).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(patches(calls)).toHaveLength(0)
  })

  it('"Save only" patches without rebuilding and shows backend warnings', async () => {
    const user = userEvent.setup()
    const calls = setup({ path: '/settings/indexing' })
    const dialog = await changeModel(user)
    await user.click(within(dialog).getByRole('button', { name: 'Save only' }))
    await waitFor(() => expect(patches(calls)).toHaveLength(1))
    expect(patches(calls)[0]?.body).toEqual({ indexing: { embedding_model_id: 'BAAI/new' } })
    expect(await screen.findByText(/hf download BAAI\/new/)).toBeInTheDocument()
    expect(calls.some((call) => call.path === '/index/rebuild')).toBe(false)
  })

  it('"Save & re-index all" patches then rebuilds and reports the queue size', async () => {
    const user = userEvent.setup()
    const calls = setup({ path: '/settings/indexing', rebuildQueued: 7 })
    const dialog = await changeModel(user)
    await user.click(within(dialog).getByRole('button', { name: 'Save & re-index all' }))
    expect(await screen.findByText(/7 files queued for re-indexing/)).toBeInTheDocument()
    const order = calls
      .filter((call) => call.method !== 'GET')
      .map((call) => `${call.method} ${call.path}`)
    expect(order).toEqual(['PATCH /settings', 'POST /index/rebuild'])
  })
})

describe('Storage settings', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('saves system available space and restores the selected mode', async () => {
    const user = userEvent.setup()
    const calls = setup({ path: '/settings/storage' })
    const mode = await screen.findByLabelText('Storage budget mode')
    await user.selectOptions(mode, 'system')
    expect(screen.queryByLabelText('Storage budget (MB)')).not.toBeInTheDocument()
    expect(screen.getByText(/space is shared with other applications/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Save budget' }))
    await waitFor(() => expect(patches(calls)).toHaveLength(1))
    expect(patches(calls)[0]?.body).toEqual({ storage: { storage_budget_mb: -1 } })
    await waitFor(() => expect(screen.getByRole('button', { name: 'Save budget' })).toBeDisabled())
    expect(screen.getByLabelText('Storage budget mode')).toHaveValue('system')
    await user.selectOptions(screen.getByLabelText('Storage budget mode'), 'custom')
    expect(screen.getByLabelText('Storage budget (MB)')).toBeInTheDocument()
  })

  it('supports disabling the budget and rejects invalid custom budgets', async () => {
    const user = userEvent.setup()
    const calls = setup({ path: '/settings/storage' })
    const mode = await screen.findByLabelText('Storage budget mode')
    const budget = screen.getByLabelText('Storage budget (MB)')
    for (const invalid of ['0', '10000001']) {
      await user.clear(budget)
      await user.type(budget, invalid)
      await user.click(screen.getByRole('button', { name: 'Save budget' }))
      expect(await screen.findByRole('alert')).toHaveTextContent('between 1 and 10000000')
      expect(patches(calls)).toHaveLength(0)
    }
    await user.selectOptions(mode, 'none')
    await user.click(screen.getByRole('button', { name: 'Save budget' }))
    await waitFor(() => expect(patches(calls)).toHaveLength(1))
    expect(patches(calls)[0]?.body).toEqual({ storage: { storage_budget_mb: 0 } })
  })

  it('shows usage, log rotation and saves the budget', async () => {
    const user = userEvent.setup()
    const calls = setup({ path: '/settings/storage' })
    expect(await screen.findByText('Scalable_Systems/D2/lifevault/data')).toBeInTheDocument()
    expect(
      screen.queryByText('/home/me/Scalable_Systems/D2/lifevault/data'),
    ).not.toBeInTheDocument()
    expect(screen.getByText('/home/me/.lifevault/logs')).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'Uploads usage' })).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'Uploads usage' })).toHaveAttribute(
      'aria-valuetext',
      expect.stringContaining('5.0 MB'),
    )
    expect(screen.getByText('lifevault.log')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save backup ZIP' })).toBeEnabled()
    const budget = screen.getByLabelText('Storage budget (MB)')
    await user.clear(budget)
    await user.type(budget, '4096')
    await user.click(screen.getByRole('button', { name: 'Save budget' }))
    await waitFor(() => expect(patches(calls)).toHaveLength(1))
    expect(patches(calls)[0]?.body).toEqual({ storage: { storage_budget_mb: 4096 } })
  })

  it('does not request a backup if the user cancels the save dialog', async () => {
    const user = userEvent.setup()
    const picker = vi.fn().mockRejectedValue(new DOMException('Canceled', 'AbortError'))
    vi.stubGlobal('showSaveFilePicker', picker)
    const calls = setup({ path: '/settings/storage' })
    const save = await screen.findByRole('button', { name: 'Save backup ZIP' })
    await user.click(save)
    expect(picker).toHaveBeenCalledWith(
      expect.objectContaining({
        suggestedName: expect.stringMatching(/^lifevault-backup-.+\.zip$/),
      }),
    )
    expect(save).toBeEnabled()
    expect(calls.some((call) => call.path === '/settings/backup')).toBe(false)
  })

  it('shows a backup request failure without reporting success', async () => {
    setup({ path: '/settings/storage' })
    await userEvent.click(await screen.findByRole('button', { name: 'Save backup ZIP' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Restart LifeVault and try again.')
    expect(screen.getByRole('button', { name: 'Save backup ZIP' })).toBeEnabled()
  })

  it('writes the backup to the chosen destination before reporting success', async () => {
    const bytes = new Uint8Array([0x50, 0x4b, 3, 4])
    const write = vi.fn<(chunk: Uint8Array) => void>()
    const close = vi.fn()
    vi.stubGlobal(
      'showSaveFilePicker',
      vi.fn().mockResolvedValue({
        createWritable: async () => new WritableStream({ write: (chunk) => write(chunk), close }),
      }),
    )
    setup({
      path: '/settings/storage',
      backup: () => new Response(bytes, { headers: { 'Content-Type': 'application/zip' } }),
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Save backup ZIP' }))
    expect(await screen.findByText('Backup saved.')).toBeInTheDocument()
    expect(write.mock.calls.flatMap(([chunk]) => Array.from(chunk))).toEqual(Array.from(bytes))
    expect(close).toHaveBeenCalledOnce()
  })
})

describe('About settings', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('shows versions, statuses and Ollama setup instructions when it is missing', async () => {
    const user = userEvent.setup()
    const calls = setup({ path: '/settings/about' })
    expect(await screen.findByText('1.2.3')).toBeInTheDocument()
    expect(screen.getByText('3.12.1')).toBeInTheDocument()
    expect(await screen.findByText('Search ready')).toBeInTheDocument()
    expect(screen.getByText('AI answers not ready')).toBeInTheDocument()
    expect(screen.getByText('tesseract not found')).toBeInTheDocument()
    const setupNote = await screen.findByRole('note', { name: 'Ollama setup instructions' })
    expect(setupNote).toHaveTextContent('ollama serve')
    expect(setupNote).toHaveTextContent('ollama pull llama3.2:3b')
    expect(screen.getByText('React', { selector: 'a' })).toHaveAttribute(
      'href',
      'https://react.dev',
    )

    const before = calls.filter((call) => call.path === '/health/dependencies').length
    await user.click(screen.getByRole('button', { name: 'Refresh' }))
    await waitFor(() =>
      expect(calls.filter((call) => call.path === '/health/dependencies').length).toBeGreaterThan(
        before,
      ),
    )
  })

  it('only asks to pull the model when Ollama is reachable', async () => {
    const health: DependencyHealth = {
      ...healthMissingOllama,
      components: {
        ...healthMissingOllama.components,
        ollama: {
          status: 'error',
          detail: 'Model not installed',
          extra: {
            base_url: 'http://127.0.0.1:11434',
            model: 'llama3.2:3b',
            model_installed: false,
            installed_models: ['mistral:7b'],
          },
        },
      },
    }
    setup({ path: '/settings/about', health })
    const note = await screen.findByRole('note', { name: 'Ollama setup instructions' })
    expect(note).toHaveTextContent('ollama pull llama3.2:3b')
    expect(note).not.toHaveTextContent('ollama serve')
    expect(screen.getByText('mistral:7b')).toBeInTheDocument()
  })

  it('hides the instructions when Ollama and the model are available', async () => {
    const health: DependencyHealth = {
      ...healthMissingOllama,
      qa_ready: true,
      components: {
        ...healthMissingOllama.components,
        ollama: {
          status: 'ok',
          detail: null,
          extra: {
            base_url: 'http://127.0.0.1:11434',
            model: 'llama3.2:3b',
            model_installed: true,
            installed_models: ['llama3.2:3b'],
          },
        },
      },
    }
    setup({ path: '/settings/about', health })
    expect(await screen.findByText('AI answers ready')).toBeInTheDocument()
    expect(
      screen.queryByRole('note', { name: 'Ollama setup instructions' }),
    ).not.toBeInTheDocument()
  })
})
