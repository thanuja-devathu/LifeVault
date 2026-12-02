import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/feedback/toast'
import type { AppSettings, DocumentOut, UploadItem } from '../../types/api'
import { UploadPage } from './UploadPage'

const mocks = vi.hoisted(() => ({
  upload: vi.fn(),
  list: vi.fn(),
  reindex: vi.fn(),
  jobs: vi.fn(),
  settings: vi.fn(),
  collections: vi.fn(),
}))

vi.mock('../../services/endpoints', () => ({
  documentsApi: { upload: mocks.upload, list: mocks.list, reindex: mocks.reindex },
  jobsApi: { list: mocks.jobs },
  settingsApi: { get: mocks.settings },
  collectionsApi: { list: mocks.collections },
  dashboardApi: { summary: vi.fn() },
  healthApi: {},
}))

function makeSettings(autoIndex = true): AppSettings {
  return {
    general: { auto_index: autoIndex },
    indexing: { max_upload_mb: 5 },
  } as AppSettings
}

function makeDoc(overrides: Partial<DocumentOut> = {}): DocumentOut {
  return {
    id: 'doc1',
    original_filename: 'a.pdf',
    extension: 'pdf',
    mime_type: 'application/pdf',
    file_size_bytes: 10,
    sha256: 'x',
    created_at: '',
    modified_at: '',
    indexed_at: null,
    status: 'queued',
    page_count: null,
    language: null,
    category: null,
    summary: null,
    summary_source: null,
    keywords: [],
    error_code: null,
    error_message: null,
    chunk_count: 0,
    ocr_used: false,
    warnings: [],
    collections: [],
    job_id: 'job1',
    can_preview_native: true,
    ...overrides,
  }
}

const accepted = (filename: string, doc: DocumentOut): UploadItem => ({
  filename,
  outcome: 'accepted',
  document: doc,
  job_id: doc.job_id,
  duplicate_of: null,
  error: null,
})

const duplicate = (filename: string): UploadItem => ({
  filename,
  outcome: 'duplicate',
  document: null,
  job_id: null,
  duplicate_of: { id: 'old', original_filename: 'old-version.pdf' },
  error: null,
})

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={['/files/upload']}>
          <UploadPage pollIntervalMs={30} />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

function pdf(name: string): File {
  return new File(['%PDF'], name, { type: 'application/pdf' })
}

describe('UploadPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.settings.mockResolvedValue(makeSettings())
    mocks.collections.mockResolvedValue({ items: [{ id: 'c1', name: 'Travel' }] })
    mocks.jobs.mockResolvedValue({ items: [] })
  })

  it('lists accepted formats and the configured size limit', async () => {
    renderPage()
    expect(
      await screen.findByText(/PDF, PNG, JPG\/JPEG, DOCX, TXT, CSV, XLSX \(max 5 MB per file\)/),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to My Files' })).toHaveAttribute('href', '/files')
  })

  it('rejects unsupported files client-side and never uploads them', async () => {
    const user = userEvent.setup({ applyAccept: false })
    renderPage()
    await user.upload(screen.getByLabelText('Choose files to upload'), [
      new File(['x'], 'malware.exe'),
    ])
    expect(
      await screen.findByText(/Not uploaded — \.exe files are not supported/),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Upload & Index/ })).toBeDisabled()
    expect(mocks.upload).not.toHaveBeenCalled()
  })

  it('rejects empty and oversized files', async () => {
    const user = userEvent.setup()
    renderPage()
    const big = new File([new Uint8Array(6 * 1024 * 1024)], 'huge.pdf')
    await user.upload(screen.getByLabelText('Choose files to upload'), [
      big,
      new File([], 'empty.txt'),
    ])
    expect(await screen.findByText(/Larger than the 5 MB limit/)).toBeInTheDocument()
    expect(screen.getByText(/File is empty/)).toBeInTheDocument()
  })

  it('removes a selected file', async () => {
    const user = userEvent.setup()
    renderPage()
    await user.upload(screen.getByLabelText('Choose files to upload'), pdf('a.pdf'))
    await user.click(await screen.findByRole('button', { name: 'Remove a.pdf' }))
    expect(screen.queryByText('a.pdf')).not.toBeInTheDocument()
  })

  it('uploads valid files, sends the collection and shows real stage labels', async () => {
    const user = userEvent.setup()
    mocks.upload.mockResolvedValue({
      items: [accepted('a.pdf', makeDoc({ status: 'validating' }))],
    })
    let release: () => void = () => undefined
    const gate = new Promise<void>((resolve) => {
      release = resolve
    })
    let releaseIndexed: () => void = () => undefined
    const indexedGate = new Promise<void>((resolve) => {
      releaseIndexed = resolve
    })
    mocks.list
      .mockImplementationOnce(async () => {
        await gate
        return { items: [makeDoc({ status: 'embedding' })], total: 1, page: 1, page_size: 100 }
      })
      .mockImplementation(async () => {
        await indexedGate
        return { items: [makeDoc({ status: 'indexed' })], total: 1, page: 1, page_size: 100 }
      })
    renderPage()
    await user.upload(screen.getByLabelText('Choose files to upload'), pdf('a.pdf'))
    await user.selectOptions(await screen.findByLabelText('Add to collection (optional)'), 'c1')
    await user.click(screen.getByRole('button', { name: /Upload & Index/ }))

    await waitFor(() =>
      expect(mocks.upload).toHaveBeenCalledWith([expect.any(File)], {
        duplicate_policy: 'skip',
        collection_id: 'c1',
      }),
    )
    expect(await screen.findByText('Validating')).toBeInTheDocument()
    release()
    expect(await screen.findByText('Embedding')).toBeInTheDocument()
    expect(screen.queryByText(/%/)).not.toBeInTheDocument()
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument()
    releaseIndexed()
    expect(await screen.findByText('Indexed')).toBeInTheDocument()
    expect(mocks.list).toHaveBeenCalledWith({ ids: ['doc1'], page_size: 100 })
    expect(screen.getByRole('link', { name: 'View in My Files' })).toHaveAttribute('href', '/files')
  })

  it('shows measured progress only when the job reports it', async () => {
    const user = userEvent.setup()
    mocks.upload.mockResolvedValue({ items: [accepted('a.pdf', makeDoc({ status: 'embedding' }))] })
    mocks.list.mockResolvedValue({
      items: [makeDoc({ status: 'embedding' })],
      total: 1,
      page: 1,
      page_size: 100,
    })
    mocks.jobs.mockResolvedValue({
      items: [{ id: 'job1', document_id: 'doc1', progress_value: 0.5 }],
    })
    renderPage()
    await user.upload(screen.getByLabelText('Choose files to upload'), pdf('a.pdf'))
    await user.click(await screen.findByRole('button', { name: /Upload & Index/ }))
    const bar = await screen.findByRole('progressbar')
    expect(bar).toHaveAttribute('aria-valuenow', '50')
  })

  it('offers Skip and Replace for duplicates', async () => {
    const user = userEvent.setup()
    mocks.upload.mockResolvedValueOnce({ items: [duplicate('a.pdf')] })
    renderPage()
    await user.upload(screen.getByLabelText('Choose files to upload'), pdf('a.pdf'))
    await user.click(await screen.findByRole('button', { name: /Upload & Index/ }))
    expect(await screen.findByText('old-version.pdf')).toBeInTheDocument()
    expect(screen.getByText(/Already indexed as/)).toBeInTheDocument()

    mocks.upload.mockResolvedValueOnce({
      items: [accepted('a.pdf', makeDoc({ status: 'extracting' }))],
    })
    mocks.list.mockResolvedValue({
      items: [makeDoc({ status: 'extracting' })],
      total: 1,
      page: 1,
      page_size: 100,
    })
    await user.click(screen.getByRole('button', { name: 'Replace' }))
    await waitFor(() => expect(mocks.upload).toHaveBeenCalledTimes(2))
    expect(mocks.upload).toHaveBeenLastCalledWith([expect.any(File)], {
      duplicate_policy: 'replace',
      collection_id: undefined,
    })
    expect(await screen.findByText('Extracting text')).toBeInTheDocument()
    expect(screen.queryByText(/Already indexed as/)).not.toBeInTheDocument()
  })

  it('lets the user skip a duplicate without uploading again', async () => {
    const user = userEvent.setup()
    mocks.upload.mockResolvedValue({ items: [duplicate('a.pdf')] })
    renderPage()
    await user.upload(screen.getByLabelText('Choose files to upload'), pdf('a.pdf'))
    await user.click(await screen.findByRole('button', { name: /Upload & Index/ }))
    await user.click(await screen.findByRole('button', { name: 'Skip' }))
    expect(
      await screen.findByText(/Skipped — already indexed as old-version\.pdf/),
    ).toBeInTheDocument()
    expect(mocks.upload).toHaveBeenCalledTimes(1)
  })

  it('one rejected file does not block the others', async () => {
    const user = userEvent.setup()
    mocks.upload.mockResolvedValue({
      items: [
        accepted('good.pdf', makeDoc({ status: 'queued' })),
        {
          filename: 'bad.pdf',
          outcome: 'rejected',
          document: null,
          job_id: null,
          duplicate_of: null,
          error: { code: 'UNSUPPORTED_FILE_TYPE', message: 'Not a real PDF' },
        },
      ],
    })
    mocks.list.mockResolvedValue({
      items: [makeDoc({ status: 'chunking' })],
      total: 1,
      page: 1,
      page_size: 100,
    })
    renderPage()
    await user.upload(screen.getByLabelText('Choose files to upload'), [
      pdf('good.pdf'),
      pdf('bad.pdf'),
    ])
    await user.click(await screen.findByRole('button', { name: /Upload & Index/ }))
    expect(await screen.findByText(/Rejected — Not a real PDF/)).toBeInTheDocument()
    expect(await screen.findByText('Chunking')).toBeInTheDocument()
  })

  it('retries failed indexing via reindex', async () => {
    const user = userEvent.setup()
    mocks.upload.mockResolvedValue({ items: [accepted('a.pdf', makeDoc())] })
    mocks.list
      .mockResolvedValueOnce({
        items: [makeDoc({ status: 'failed', error_message: 'OCR crashed' })],
        total: 1,
        page: 1,
        page_size: 100,
      })
      .mockResolvedValue({
        items: [makeDoc({ status: 'indexed' })],
        total: 1,
        page: 1,
        page_size: 100,
      })
    mocks.reindex.mockResolvedValue(makeDoc({ status: 'queued' }))
    renderPage()
    await user.upload(screen.getByLabelText('Choose files to upload'), pdf('a.pdf'))
    await user.click(await screen.findByRole('button', { name: /Upload & Index/ }))
    expect(await screen.findByText(/OCR crashed/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Retry' }))
    await waitFor(() => expect(mocks.reindex).toHaveBeenCalledWith('doc1'))
    expect(await screen.findByText('Indexed')).toBeInTheDocument()
  })

  it('explains that files stay queued when auto-index is off', async () => {
    const user = userEvent.setup()
    mocks.settings.mockResolvedValue(makeSettings(false))
    mocks.upload.mockResolvedValue({ items: [accepted('a.pdf', makeDoc())] })
    renderPage()
    expect(await screen.findByText(/Auto-index is turned off/)).toBeInTheDocument()
    await user.upload(screen.getByLabelText('Choose files to upload'), pdf('a.pdf'))
    await user.click(await screen.findByRole('button', { name: /Upload & Index/ }))
    const row = (await screen.findByText(/waiting to be indexed from My Files/)).closest('li')
    expect(row).not.toBeNull()
    expect(within(row as HTMLElement).getByText('a.pdf')).toBeInTheDocument()
    expect(mocks.list).not.toHaveBeenCalled()
  })

  it('reports an upload request failure and allows retrying', async () => {
    const user = userEvent.setup()
    mocks.upload.mockRejectedValueOnce(new Error('Cannot reach backend'))
    renderPage()
    await user.upload(screen.getByLabelText('Choose files to upload'), pdf('a.pdf'))
    await user.click(await screen.findByRole('button', { name: /Upload & Index/ }))
    expect(await screen.findByText(/Upload failed — Cannot reach backend/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Upload & Index/ })).toBeEnabled()
  })
})
