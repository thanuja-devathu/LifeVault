import type { ContentBlock, SheetPreview, SourceLocator } from '../../types/api'

export interface ViewerParams {
  page: number | null
  sheet: string | null
  row: number | null
  para: number | null
  line: number | null
  q: string
  chunk: string | null
}

function positiveInt(value: string | null): number | null {
  if (value === null) return null
  const parsedNumber = Number.parseInt(value, 10)
  return Number.isFinite(parsedNumber) && parsedNumber > 0 ? parsedNumber : null
}

export function readViewerParams(params: URLSearchParams): ViewerParams {
  return {
    page: positiveInt(params.get('page')),
    sheet: params.get('sheet') || null,
    row: positiveInt(params.get('row')),
    para: positiveInt(params.get('para')),
    line: positiveInt(params.get('line')),
    q: params.get('q') ?? '',
    chunk: params.get('chunk') || null,
  }
}

/** URL params that point the viewer at a locator; the query term is carried over by the caller. */
export function locatorToParams(source: SourceLocator): URLSearchParams {
  const params = new URLSearchParams()
  if (source.page_number != null) params.set('page', String(source.page_number))
  if (source.sheet_name) params.set('sheet', source.sheet_name)
  if (source.row_start != null) params.set('row', String(source.row_start))
  if (source.paragraph_start != null) params.set('para', String(source.paragraph_start))
  if (source.paragraph_start == null && source.line_start != null) {
    params.set('line', String(source.line_start))
  }
  return params
}

export function queryTerms(query: string): string[] {
  return query
    .split(/\s+/)
    .map((term) => term.trim())
    .filter((term) => term.length >= 2)
}

export interface BlockTarget {
  page: number | null
  sheet: string | null
  row: number | null
  para: number | null
  line: number | null
}

function within(value: number, start: number | null, end: number | null): boolean {
  return start != null && value >= start && value <= (end ?? start)
}

/** Index of the block a deep link points at, or -1 when nothing in the extracted text matches. */
export function findTargetBlock(blocks: ContentBlock[], target: BlockTarget): number {
  const find = (test: (sourceLocator: SourceLocator) => boolean) =>
    blocks.findIndex((block) => test(block.locator))
  if (target.para != null) {
    const para = target.para
    const i = find((sourceLocator) =>
      within(para, sourceLocator.paragraph_start, sourceLocator.paragraph_end),
    )
    if (i >= 0) return i
  }
  if (target.sheet && target.row != null) {
    const { sheet, row } = target
    const i = find(
      (sourceLocator) =>
        sourceLocator.sheet_name === sheet &&
        within(row, sourceLocator.row_start, sourceLocator.row_end),
    )
    if (i >= 0) return i
  }
  if (target.line != null) {
    const line = target.line
    const i = find((sourceLocator) =>
      within(line, sourceLocator.line_start, sourceLocator.line_end),
    )
    if (i >= 0) return i
  }
  if (target.page != null) {
    const page = target.page
    return find((sourceLocator) => sourceLocator.page_number === page)
  }
  return -1
}

/** An explicit position in the URL wins; otherwise fall back to the selected search match. */
export function resolveTarget(
  params: ViewerParams,
  chunkSource: SourceLocator | undefined,
): BlockTarget {
  const hasExplicitTarget =
    params.page != null || params.para != null || params.row != null || params.line != null
  if (chunkSource && !hasExplicitTarget) {
    return {
      page: chunkSource.page_number,
      sheet: chunkSource.sheet_name,
      row: chunkSource.row_start,
      para: chunkSource.paragraph_start,
      line: chunkSource.line_start,
    }
  }
  return {
    page: params.page,
    sheet: params.sheet,
    row: params.row,
    para: params.para,
    line: params.line,
  }
}

/** PDF page to show, clamped to the document's page count. */
export function resolvePdfPage(
  params: ViewerParams,
  chunkSource: SourceLocator | undefined,
  pageCount: number | null,
): number {
  const requested = params.page ?? chunkSource?.page_number ?? 1
  return Math.min(Math.max(requested, 1), pageCount ?? Infinity)
}

/** Sheet named in the URL, else the first non-empty sheet, else the first sheet. */
export function pickActiveSheet(sheets: SheetPreview[], name: string | null): SheetPreview | null {
  return (
    sheets.find((sheet) => sheet.name === name) ??
    sheets.find((sheet) => sheet.rows.length > 0) ??
    sheets[0] ??
    null
  )
}
