import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/feedback/toast'
import { ApiError } from '../../services/api-client'
import type { DocumentOut, Page } from '../../types/api'
import { FilesPage } from './FilesPage'

const mocks = vi.hoisted(() => ({
  list: vi.fn(),
  remove: vi.fn(),
  bulkDelete: vi.fn(),
  reindex: vi.fn(),
  rename: vi.fn(),
  collections: vi.fn(),
  addDocuments: vi.fn(),
}))

vi.mock('../../services/endpoints', () => ({
  documentsApi: {
    list: mocks.list,
    remove: mocks.remove,
    bulkDelete: mocks.bulkDelete,
    reindex: mocks.reindex,
    rename: mocks.rename,
  },
  collectionsApi: { list: mocks.collections, addDocuments: mocks.addDocuments },
  settingsApi: { get: vi.fn() },
  dashboardApi: { summary: vi.fn() },
  healthApi: {},
}))

function makeDoc(overrides: Partial<DocumentOut> = {}): DocumentOut {
  return {
    id: 'd1',
    original_filename: 'report.pdf',
    extension: 'pdf',
    mime_type: 'application/pdf',
    file_size_bytes: 2048,
    sha256: 'abc',
    created_at: '2026-01-31T10:24:00Z',
    modified_at: '2026-01-31T10:24:00Z',
    indexed_at: '2026-01-31T10:25:00Z',
    status: 'indexed',
    page_count: 3,
    language: null,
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

function pageOf(items: DocumentOut[]): Page<DocumentOut> {
  return { items, total: items.length, page: 1, page_size: 20 }
}

function renderPage(path = '/files', pollIntervalMs = 40) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={[path]}>
          <FilesPage pollIntervalMs={pollIntervalMs} />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

describe('FilesPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.collections.mockResolvedValue({
      items: [
        {
          id: 'c1',
          name: 'Travel',
          description: null,
          file_count: 2,
          created_at: '',
          updated_at: '',
        },
      ],
    })
  })

  it('renders the file table with metadata and a link to the viewer', async () => {
    mocks.list.mockResolvedValue(
      pageOf([
        makeDoc({ collections: [{ id: 'c1', name: 'Travel' }] }),
        makeDoc({ id: 'd2', original_filename: 'notes.txt', extension: 'txt' }),
      ]),
    )
    renderPage()
    const link = await screen.findByRole('link', { name: 'report.pdf' })
    expect(link).toHaveAttribute('href', '/documents/d1')
    const row = screen.getByRole('row', { name: /report\.pdf/ })
    expect(within(row).getByText('2.0 KB')).toBeInTheDocument()
    expect(within(row).getByText('Travel')).toBeInTheDocument()
    expect(within(row).getByText('Indexed')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'notes.txt' })).toBeInTheDocument()
    expect(mocks.list).toHaveBeenCalledWith(
      expect.objectContaining({ page_size: 20, sort: 'newest' }),
    )
  })

  it('tells the user when a file was only partly indexed', async () => {
    mocks.list.mockResolvedValue(
      pageOf([makeDoc({ warnings: ['Indexed only the first 50000 rows'] })]),
    )
    renderPage()
    const row = await screen.findByRole('row', { name: /report\.pdf/ })
    expect(within(row).getByText('Indexed only the first 50000 rows')).toBeInTheDocument()
  })

  it('shows an empty state when there are no files', async () => {
    mocks.list.mockResolvedValue(pageOf([]))
    renderPage()
    expect(await screen.findByText('No files yet')).toBeInTheDocument()
  })

  it('shows a different empty state when filters match nothing', async () => {
    mocks.list.mockResolvedValue(pageOf([]))
    renderPage('/files?collection=c1')
    expect(await screen.findByText('No files match your filters')).toBeInTheDocument()
    expect(mocks.list).toHaveBeenCalledWith(expect.objectContaining({ collection_id: 'c1' }))
  })

  it('shows an error state with retry', async () => {
    mocks.list.mockRejectedValueOnce(new Error('boom'))
    mocks.list.mockResolvedValue(pageOf([makeDoc()]))
    renderPage()
    expect(await screen.findByRole('alert')).toHaveTextContent('boom')
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('link', { name: 'report.pdf' })).toBeInTheDocument()
  })

  it('debounces filename search', async () => {
    mocks.list.mockResolvedValue(pageOf([makeDoc()]))
    renderPage()
    await screen.findByRole('link', { name: 'report.pdf' })
    await userEvent.type(screen.getByLabelText('Search files by name'), 'rep')
    await waitFor(() =>
      expect(mocks.list).toHaveBeenLastCalledWith(expect.objectContaining({ q: 'rep' })),
    )
    expect(mocks.list.mock.calls.some(([params]) => params.q === 'r')).toBe(false)
  })

  it('confirms before deleting a file', async () => {
    mocks.list.mockResolvedValue(pageOf([makeDoc()]))
    mocks.remove.mockResolvedValue(undefined)
    renderPage()
    await screen.findByRole('link', { name: 'report.pdf' })
    await userEvent.click(screen.getByRole('button', { name: 'Actions for report.pdf' }))
    await userEvent.click(screen.getByRole('menuitem', { name: 'Delete' }))
    const dialog = screen.getByRole('dialog')
    expect(mocks.remove).not.toHaveBeenCalled()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(mocks.remove).toHaveBeenCalledWith('d1'))
    expect(await screen.findByText('Deleted report.pdf')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('does not delete when the confirmation is cancelled', async () => {
    mocks.list.mockResolvedValue(pageOf([makeDoc()]))
    renderPage()
    await screen.findByRole('link', { name: 'report.pdf' })
    await userEvent.click(screen.getByRole('button', { name: 'Actions for report.pdf' }))
    await userEvent.click(screen.getByRole('menuitem', { name: 'Delete' }))
    await userEvent.click(
      within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancel' }),
    )
    expect(mocks.remove).not.toHaveBeenCalled()
  })

  it('bulk deletes selected files', async () => {
    mocks.list.mockResolvedValue(
      pageOf([makeDoc(), makeDoc({ id: 'd2', original_filename: 'b.pdf' })]),
    )
    mocks.bulkDelete.mockResolvedValue({ deleted: 2 })
    renderPage()
    await screen.findByRole('link', { name: 'report.pdf' })
    await userEvent.click(screen.getByLabelText('Select all files on this page'))
    expect(screen.getByText('2 selected')).toBeInTheDocument()
    const bar = screen.getByRole('region', { name: 'Bulk actions' })
    await userEvent.click(within(bar).getByRole('button', { name: 'Delete' }))
    await userEvent.click(
      within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete' }),
    )
    await waitFor(() => expect(mocks.bulkDelete).toHaveBeenCalledWith(['d1', 'd2']))
    expect(await screen.findByText('Deleted 2 files')).toBeInTheDocument()
  })

  it('moves a file to a collection', async () => {
    mocks.list.mockResolvedValue(pageOf([makeDoc()]))
    mocks.addDocuments.mockResolvedValue({ id: 'c1', name: 'Travel' })
    renderPage()
    await screen.findByRole('link', { name: 'report.pdf' })
    await userEvent.click(screen.getByRole('button', { name: 'Actions for report.pdf' }))
    await userEvent.click(screen.getByRole('menuitem', { name: 'Move to collection' }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.click(await within(dialog).findByRole('radio', { name: /Travel/ }))
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add to collection' }))
    await waitFor(() => expect(mocks.addDocuments).toHaveBeenCalledWith('c1', ['d1']))
  })

  it('polls while files are in progress and shows the real status', async () => {
    mocks.list
      .mockResolvedValueOnce(pageOf([makeDoc({ status: 'extracting', indexed_at: null })]))
      .mockResolvedValue(pageOf([makeDoc({ status: 'indexed' })]))
    renderPage()
    const row = await screen.findByRole('row', { name: /report\.pdf/ })
    expect(within(row).getByText('Extracting')).toBeInTheDocument()
    await waitFor(() =>
      expect(
        within(screen.getByRole('row', { name: /report\.pdf/ })).getByText('Indexed'),
      ).toBeInTheDocument(),
    )
    const callsAfterDone = mocks.list.mock.calls.length
    await new Promise((resolve) => setTimeout(resolve, 150))
    expect(mocks.list.mock.calls.length).toBe(callsAfterDone)
  })

  describe('rename', () => {
    async function openRenameDialog() {
      mocks.list.mockResolvedValue(pageOf([makeDoc()]))
      renderPage()
      await screen.findByRole('link', { name: 'report.pdf' })
      await userEvent.click(screen.getByRole('button', { name: 'Actions for report.pdf' }))
      await userEvent.click(screen.getByRole('menuitem', { name: 'Rename' }))
      return screen.getByRole('dialog', { name: 'Rename file' })
    }

    it('lists Rename between Download and Move to collection', async () => {
      mocks.list.mockResolvedValue(pageOf([makeDoc()]))
      renderPage()
      await screen.findByRole('link', { name: 'report.pdf' })
      await userEvent.click(screen.getByRole('button', { name: 'Actions for report.pdf' }))
      expect(screen.getAllByRole('menuitem').map((menuItem) => menuItem.textContent)).toEqual([
        'Open',
        'Download',
        'Rename',
        'Move to collection',
        'Re-index',
        'Delete',
      ])
    })

    it('opens a dialog prefilled with the current file name', async () => {
      const dialog = await openRenameDialog()
      expect(within(dialog).getByLabelText('File name')).toHaveValue('report.pdf')
      expect(within(dialog).getByRole('button', { name: 'Rename' })).toBeDisabled()
    })

    it('submits the new name, confirms with a toast and refreshes the list', async () => {
      mocks.rename.mockResolvedValue(makeDoc({ original_filename: 'Annual report.pdf' }))
      const dialog = await openRenameDialog()
      const input = within(dialog).getByLabelText('File name')
      await userEvent.clear(input)
      await userEvent.type(input, 'Annual report.pdf')
      await userEvent.click(within(dialog).getByRole('button', { name: 'Rename' }))

      await waitFor(() => expect(mocks.rename).toHaveBeenCalledWith('d1', 'Annual report.pdf'))
      expect(await screen.findByText('Renamed report.pdf to Annual report.pdf')).toBeInTheDocument()
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
      await waitFor(() => expect(mocks.list.mock.calls.length).toBeGreaterThan(1))
    })

    it('shows the server validation message inline and keeps the dialog open', async () => {
      mocks.rename.mockRejectedValue(
        new ApiError(422, { code: 'VALIDATION_ERROR', message: 'File extension must stay .pdf' }),
      )
      const dialog = await openRenameDialog()
      const input = within(dialog).getByLabelText('File name')
      await userEvent.clear(input)
      await userEvent.type(input, 'other.pdf')
      await userEvent.click(within(dialog).getByRole('button', { name: 'Rename' }))

      expect(await within(dialog).findByRole('alert')).toHaveTextContent(
        'File extension must stay .pdf',
      )
      expect(screen.getByRole('dialog', { name: 'Rename file' })).toBeInTheDocument()
    })

    it('blocks an extension change without calling the API', async () => {
      const dialog = await openRenameDialog()
      const input = within(dialog).getByLabelText('File name')
      await userEvent.clear(input)
      await userEvent.type(input, 'report.txt')
      await userEvent.click(within(dialog).getByRole('button', { name: 'Rename' }))

      expect(await within(dialog).findByRole('alert')).toHaveTextContent('Keep the .pdf extension.')
      expect(mocks.rename).not.toHaveBeenCalled()
    })
  })

  it('shows the error and a retry action for failed files', async () => {
    mocks.list.mockResolvedValue(
      pageOf([makeDoc({ status: 'failed', error_message: 'Could not read PDF' })]),
    )
    mocks.reindex.mockResolvedValue(makeDoc({ status: 'queued' }))
    renderPage()
    expect(await screen.findByText('Could not read PDF')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Retry indexing report.pdf' }))
    await waitFor(() => expect(mocks.reindex).toHaveBeenCalledWith('d1'))
  })
})
