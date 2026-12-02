import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../components/feedback/toast'
import { ApiError } from '../../services/api-client'
import type {
  ContentBlock,
  DocumentContent,
  DocumentOut,
  SheetPreview,
  SourceLocator,
} from '../../types/api'
import { DocumentViewerPage } from './DocumentViewerPage'

const mocks = vi.hoisted(() => ({
  get: vi.fn(),
  content: vi.fn(),
  matches: vi.fn(),
  reindex: vi.fn(),
}))

vi.mock('../../services/endpoints', () => ({
  documentsApi: {
    get: mocks.get,
    content: mocks.content,
    matches: mocks.matches,
    reindex: mocks.reindex,
  },
}))

function makeDoc(overrides: Partial<DocumentOut> = {}): DocumentOut {
  return {
    id: 'd1',
    original_filename: 'admissions.pdf',
    extension: 'pdf',
    mime_type: 'application/pdf',
    file_size_bytes: 1_800_000,
    sha256: 'abc',
    created_at: '2026-01-31T10:24:00Z',
    modified_at: '2026-01-31T10:24:00Z',
    indexed_at: '2026-01-31T10:25:00Z',
    status: 'indexed',
    page_count: 12,
    language: 'en',
    category: 'Education',
    summary: 'A short summary of admissions.',
    summary_source: 'rule',
    keywords: ['ielts', 'tuition'],
    error_code: null,
    error_message: null,
    chunk_count: 4,
    ocr_used: false,
    warnings: [],
    collections: [{ id: 'c1', name: 'University' }],
    job_id: null,
    can_preview_native: true,
    ...overrides,
  }
}

function loc(overrides: Partial<SourceLocator> = {}): SourceLocator {
  return {
    label: 'Page 1',
    page_number: null,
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

function content(
  doc: DocumentOut,
  overrides: Partial<DocumentContent> & Pick<DocumentContent, 'preview'>,
): DocumentContent {
  return { document: doc, file_url: null, blocks: [], sheets: [], ...overrides }
}

function LocationProbe() {
  const location = useLocation()
  return <output data-testid="search">{location.search}</output>
}

function renderViewer(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/documents/:id" element={<DocumentViewerPage pollIntervalMs={40} />} />
          </Routes>
          <LocationProbe />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

describe('DocumentViewerPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('embeds the PDF at the requested page and pages with its own controls', async () => {
    const doc = makeDoc()
    mocks.get.mockResolvedValue(doc)
    mocks.content.mockResolvedValue(
      content(doc, { preview: 'pdf', file_url: '/api/v1/documents/d1/file' }),
    )
    renderViewer('/documents/d1?page=4')

    const frame = await screen.findByTitle(/PDF preview of admissions\.pdf/)
    expect(frame.getAttribute('src')).toContain('/api/v1/documents/d1/file#page=4')
    expect(screen.getByText('Page 4 of 12')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Next page' }))
    expect(screen.getByTitle(/PDF preview/).getAttribute('src')).toContain('#page=5')
    expect(screen.getByTestId('search')).toHaveTextContent('page=5')

    await userEvent.click(screen.getByRole('button', { name: 'Zoom in' }))
    expect(screen.getByTitle(/PDF preview/).getAttribute('src')).toContain('zoom=125')

    expect(screen.getByRole('heading', { name: 'admissions.pdf' })).toBeInTheDocument()
    expect(screen.getByText(/12 pages/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Download original' })).toHaveAttribute(
      'href',
      expect.stringContaining('/documents/d1/download'),
    )
    const open = screen.getByRole('link', { name: 'Open original' })
    expect(open).toHaveAttribute('target', '_blank')
  })

  it('hides "Open original" when the file cannot be previewed natively', async () => {
    const doc = makeDoc({ extension: 'docx', can_preview_native: false, page_count: null })
    mocks.get.mockResolvedValue(doc)
    mocks.content.mockResolvedValue(content(doc, { preview: 'text' }))
    renderViewer('/documents/d1')
    await screen.findByText('No extracted text')
    expect(screen.queryByRole('link', { name: 'Open original' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Download original' })).toBeInTheDocument()
  })

  it('shows a table with the target row highlighted and requests the deep-linked row', async () => {
    const doc = makeDoc({ extension: 'xlsx', original_filename: 'scores.xlsx', page_count: null })
    const sheet: SheetPreview = {
      name: 'Sheet1',
      columns: ['Test', 'Score'],
      rows: [
        { row_number: 2, cells: ['IELTS', '7.0'] },
        { row_number: 3, cells: ['TOEFL', '80'] },
      ],
      total_rows: 450,
      offset: 0,
      truncated: true,
    }
    mocks.get.mockResolvedValue(doc)
    mocks.content.mockResolvedValue(
      content(doc, { preview: 'table', sheets: [sheet, { ...sheet, name: 'Other', rows: [] }] }),
    )
    renderViewer('/documents/d1?sheet=Sheet1&row=3')

    const cell = await screen.findByText('TOEFL')
    const row = cell.closest('tr')
    expect(row).toHaveAttribute('data-highlighted', 'true')
    expect(screen.getByText('IELTS').closest('tr')).not.toHaveAttribute('data-highlighted')
    expect(screen.getByRole('columnheader', { name: 'Score' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Sheet1', selected: true })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Other' })).toBeInTheDocument()
    expect(mocks.content).toHaveBeenCalledWith(
      'd1',
      expect.objectContaining({ sheet: 'Sheet1', row: 3 }),
    )

    mocks.content.mockResolvedValue(
      content(doc, {
        preview: 'table',
        sheets: [{ ...sheet, offset: 200, rows: [{ row_number: 202, cells: ['SAT', '1400'] }] }],
      }),
    )
    await userEvent.click(screen.getByRole('button', { name: 'Next rows' }))
    await screen.findByText('SAT')
    expect(mocks.content).toHaveBeenLastCalledWith(
      'd1',
      expect.objectContaining({ sheet: 'Sheet1', offset: 200, limit: 200 }),
    )
  })

  it('highlights the block matching the paragraph and the query terms', async () => {
    const doc = makeDoc({ extension: 'docx', can_preview_native: false, page_count: null })
    const blocks: ContentBlock[] = [
      {
        locator: loc({ label: 'Paragraph 1', paragraph_start: 1, paragraph_end: 1 }),
        text: 'Intro text',
        heading: 'Overview',
      },
      {
        locator: loc({ label: 'Paragraphs 2–3', paragraph_start: 2, paragraph_end: 3 }),
        text: 'Applicants need an IELTS score of 7.0',
        heading: 'Requirements',
      },
    ]
    mocks.get.mockResolvedValue(doc)
    mocks.content.mockResolvedValue(content(doc, { preview: 'text', blocks }))
    mocks.matches.mockResolvedValue({ items: [] })
    const { container } = renderViewer('/documents/d1?para=3&q=IELTS')

    expect(await screen.findByRole('heading', { name: 'Requirements' })).toBeInTheDocument()
    const active = container.querySelector('[data-highlighted="true"]')
    expect(active).toHaveTextContent('Applicants need an IELTS score')
    expect(container.querySelectorAll('[data-highlighted="true"]')).toHaveLength(1)
    expect(within(active as HTMLElement).getByText('IELTS').tagName).toBe('MARK')
  })

  it('highlights DOCX table blocks by sheet name and row', async () => {
    const doc = makeDoc({ extension: 'docx', can_preview_native: false, page_count: null })
    const blocks: ContentBlock[] = [
      { locator: loc({ paragraph_start: 1, paragraph_end: 1 }), text: 'Before', heading: null },
      {
        locator: loc({ label: 'Table 1 · row 2', sheet_name: 'Table 1', row_start: 2, row_end: 2 }),
        text: 'IELTS | 7.0',
        heading: null,
      },
    ]
    mocks.get.mockResolvedValue(doc)
    mocks.content.mockResolvedValue(content(doc, { preview: 'text', blocks }))
    const { container } = renderViewer('/documents/d1?sheet=Table%201&row=2')
    await screen.findByText('IELTS | 7.0')
    expect(container.querySelector('[data-highlighted="true"]')).toHaveTextContent('IELTS | 7.0')
    expect(mocks.content).toHaveBeenCalledWith('d1', {})
  })

  it('shows OCR and visual descriptions with separate labels under images', async () => {
    const doc = makeDoc({ extension: 'png', original_filename: 'scan.png', page_count: null })
    mocks.get.mockResolvedValue(doc)
    mocks.content.mockResolvedValue(
      content(doc, {
        preview: 'image',
        file_url: '/api/v1/documents/d1/file',
        blocks: [
          {
            locator: loc({ label: 'Image (OCR)', ocr: true }),
            text: 'Recognised words',
            heading: null,
          },
          {
            locator: loc({ label: 'Section: AI-generated image description' }),
            text: 'Snow-covered mountains rise behind a lake.',
            heading: null,
          },
        ],
      }),
    )
    renderViewer('/documents/d1')
    const img = await screen.findByRole('img', { name: 'scan.png' })
    expect(img.getAttribute('src')).toContain('/api/v1/documents/d1/file')
    expect(screen.getByText('Recognised words')).toBeInTheDocument()
    expect(screen.getByText('Image (OCR)')).toBeInTheDocument()
    expect(screen.getByText('Snow-covered mountains rise behind a lake.')).toBeInTheDocument()
    expect(screen.getByText('Section: AI-generated image description')).toBeInTheDocument()
  })

  it('lists matches for the query and navigates the preview when one is clicked', async () => {
    const doc = makeDoc()
    mocks.get.mockResolvedValue(doc)
    mocks.content.mockResolvedValue(
      content(doc, { preview: 'pdf', file_url: '/api/v1/documents/d1/file' }),
    )
    mocks.matches.mockResolvedValue({
      items: [
        {
          chunk_id: 'k1',
          snippet: 'The IELTS minimum is 7.0',
          source: loc({ label: 'Page 7', page_number: 7 }),
          score: 0.4,
        },
        {
          chunk_id: 'k2',
          snippet: 'Alternative IELTS note',
          source: loc({ label: 'Page 9', page_number: 9 }),
          score: 0.2,
        },
      ],
    })
    renderViewer('/documents/d1?q=IELTS&page=2')

    expect(await screen.findByRole('tab', { name: 'Matches', selected: true })).toBeInTheDocument()
    expect(mocks.matches).toHaveBeenCalledWith('d1', 'IELTS')
    const list = await screen.findByRole('list', { name: 'Matches' })
    expect(within(list).getByText('Page 7')).toBeInTheDocument()
    expect(within(list).getAllByText('IELTS')[0]?.tagName).toBe('MARK')

    await userEvent.click(within(list).getByText('Page 9'))
    await waitFor(() =>
      expect(screen.getByTitle(/PDF preview/).getAttribute('src')).toContain('#page=9'),
    )
    const search = screen.getByTestId('search').textContent ?? ''
    expect(search).toContain('page=9')
    expect(search).toContain('chunk=k2')
    expect(search).toContain('q=IELTS')
  })

  it('offers a within-file search when no query is set', async () => {
    const doc = makeDoc()
    mocks.get.mockResolvedValue(doc)
    mocks.content.mockResolvedValue(content(doc, { preview: 'pdf', file_url: '/f' }))
    mocks.matches.mockResolvedValue({ items: [] })
    renderViewer('/documents/d1')
    await screen.findByTitle(/PDF preview/)
    await userEvent.click(screen.getByRole('tab', { name: 'Matches' }))
    expect(mocks.matches).not.toHaveBeenCalled()
    await userEvent.type(screen.getByLabelText('Search within this file'), 'tuition{enter}')
    await waitFor(() => expect(mocks.matches).toHaveBeenCalledWith('d1', 'tuition'))
    expect(await screen.findByText(/No passages in this file match/)).toBeInTheDocument()
  })

  it('details tab labels generated metadata and shows failure info', async () => {
    const doc = makeDoc({ status: 'failed', error_message: 'Corrupt PDF' })
    mocks.get.mockResolvedValue(doc)
    mocks.content.mockResolvedValue(content(doc, { preview: 'pdf', file_url: '/f' }))
    renderViewer('/documents/d1')
    expect(await screen.findByText('Keywords (generated, rule-based)')).toBeInTheDocument()
    expect(screen.getByText('ielts')).toBeInTheDocument()
    expect(screen.getByText('Generated summary (rule-based)')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Corrupt PDF')
    expect(screen.getByText('University')).toBeInTheDocument()
  })

  it('shows not-found and error states', async () => {
    mocks.get.mockRejectedValue(new ApiError(404, { code: 'NOT_FOUND', message: 'nope' }))
    const first = renderViewer('/documents/missing')
    expect(await screen.findByText('File not found')).toBeInTheDocument()
    first.unmount()

    mocks.get.mockRejectedValue(
      new ApiError(500, { code: 'INTERNAL_ERROR', message: 'server broke' }),
    )
    renderViewer('/documents/d1')
    expect(await screen.findByRole('alert')).toHaveTextContent('server broke')
  })

  it('shows a preview error without losing the details', async () => {
    mocks.get.mockResolvedValue(makeDoc())
    mocks.content.mockRejectedValue(
      new ApiError(415, { code: 'UNSUPPORTED_FILE_TYPE', message: 'no preview' }),
    )
    renderViewer('/documents/d1')
    expect(await screen.findByText('Could not load the preview')).toBeInTheDocument()
    expect(screen.getByText('Education')).toBeInTheDocument()
  })
})
