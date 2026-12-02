import { describe, expect, it } from 'vitest'
import type { ContentBlock, SheetPreview, SourceLocator } from '../../types/api'
import {
  findTargetBlock,
  locatorToParams,
  pickActiveSheet,
  queryTerms,
  readViewerParams,
  resolvePdfPage,
  resolveTarget,
} from './locator'
import type { ViewerParams } from './locator'

function loc(partial: Partial<SourceLocator>): SourceLocator {
  return {
    label: '',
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
    ...partial,
  }
}
const block = (partial: Partial<SourceLocator>): ContentBlock => ({
  locator: loc(partial),
  text: 't',
  heading: null,
})
const none = { page: null, sheet: null, row: null, para: null, line: null }

describe('findTargetBlock', () => {
  const blocks = [
    block({ paragraph_start: 1, paragraph_end: 2, page_number: 1 }),
    block({ paragraph_start: 3, paragraph_end: 3, page_number: 2 }),
    block({ sheet_name: 'Table 1', row_start: 4, row_end: 5 }),
    block({ line_start: 10, line_end: 20 }),
  ]

  it('matches a paragraph inside a range', () => {
    expect(findTargetBlock(blocks, { ...none, para: 2 })).toBe(0)
    expect(findTargetBlock(blocks, { ...none, para: 3 })).toBe(1)
  })
  it('matches DOCX table rows by sheet name', () => {
    expect(findTargetBlock(blocks, { ...none, sheet: 'Table 1', row: 5 })).toBe(2)
    expect(findTargetBlock(blocks, { ...none, sheet: 'Table 2', row: 5 })).toBe(-1)
  })
  it('matches lines and pages', () => {
    expect(findTargetBlock(blocks, { ...none, line: 15 })).toBe(3)
    expect(findTargetBlock(blocks, { ...none, page: 2 })).toBe(1)
  })
  it('returns -1 when nothing matches', () => {
    expect(findTargetBlock(blocks, none)).toBe(-1)
    expect(findTargetBlock(blocks, { ...none, para: 99 })).toBe(-1)
  })
})

describe('viewer params', () => {
  it('parses and ignores invalid numbers', () => {
    const viewerParams = readViewerParams(
      new URLSearchParams('page=4&row=abc&para=0&sheet=S&q=x y&chunk=c'),
    )
    expect(viewerParams).toMatchObject({
      page: 4,
      row: null,
      para: null,
      sheet: 'S',
      q: 'x y',
      chunk: 'c',
    })
  })
  it('builds params from a locator', () => {
    const params = locatorToParams(loc({ page_number: 3, sheet_name: 'S', row_start: 9 }))
    expect(params.toString()).toBe('page=3&sheet=S&row=9')
  })
  it('splits query terms', () => {
    expect(queryTerms('  IELTS  a score ')).toEqual(['IELTS', 'score'])
  })
})

describe('viewer position resolution', () => {
  const params = (partial: Partial<ViewerParams> = {}): ViewerParams => ({
    ...none,
    q: '',
    chunk: null,
    ...partial,
  })
  const chunk = loc({ page_number: 7, row_start: 3, sheet_name: 'S' })

  it('prefers an explicit URL position over the selected match', () => {
    expect(resolveTarget(params({ page: 2 }), chunk)).toMatchObject({ page: 2, row: null })
    expect(resolveTarget(params(), chunk)).toMatchObject({ page: 7, row: 3, sheet: 'S' })
    expect(resolveTarget(params(), undefined)).toEqual(none)
  })
  it('clamps the PDF page to the page count', () => {
    expect(resolvePdfPage(params({ page: 99 }), undefined, 5)).toBe(5)
    expect(resolvePdfPage(params(), chunk, null)).toBe(7)
    expect(resolvePdfPage(params(), undefined, null)).toBe(1)
  })
  it('picks the named sheet, else the first non-empty one', () => {
    const sheet = (name: string, rows: number): SheetPreview => ({
      name,
      columns: [],
      rows: Array.from({ length: rows }, (_, i) => ({ row_number: i + 1, cells: [] })),
      total_rows: rows,
      offset: 0,
      truncated: false,
    })
    const sheets = [sheet('A', 0), sheet('B', 2)]
    expect(pickActiveSheet(sheets, 'A')?.name).toBe('A')
    expect(pickActiveSheet(sheets, null)?.name).toBe('B')
    expect(pickActiveSheet([], null)).toBeNull()
  })
})
