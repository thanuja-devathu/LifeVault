import { describe, expect, it } from 'vitest'
import { validateFile } from './files'
import { fileTypeLabel, formatBytes, formatMs, formatRelative, pluralize } from './format'
import { highlightSegments } from './highlight'
import { parseSearchParams, toApiFilters, toSearchParams, viewerLink } from './search-state'

describe('format', () => {
  it('formats bytes', () => {
    expect(formatBytes(0)).toBe('0 B')
    expect(formatBytes(1536)).toBe('1.5 KB')
    expect(formatBytes(482 * 1024 * 1024)).toBe('482 MB')
    expect(formatBytes(-1)).toBe('—')
  })
  it('formats relative dates and durations', () => {
    const now = new Date('2026-01-10T12:00:00Z')
    expect(formatRelative('2026-01-08T12:00:00Z', now)).toBe('2 days ago')
    expect(formatRelative('2026-01-10T11:59:50Z', now)).toBe('just now')
    expect(formatRelative(null)).toBe('—')
    expect(formatMs(420)).toBe('420 ms')
    expect(formatMs(2500)).toBe('2.50 s')
  })
  it('pluralizes counts and labels file types', () => {
    expect(pluralize(1, 'file')).toBe('1 file')
    expect(pluralize(0, 'file')).toBe('0 files')
    expect(pluralize(2, 'query', 'queries')).toBe('2 queries')
    expect(fileTypeLabel('pdf')).toBe('PDF')
  })
})

describe('highlightSegments', () => {
  it('marks matches case-insensitively and escapes regex characters', () => {
    const segs = highlightSegments('The IELTS score (7.0) is required', ['ielts', '(7.0)'])
    expect(segs.filter((segment) => segment.match).map((segment) => segment.text)).toEqual([
      'IELTS',
      '(7.0)',
    ])
    expect(highlightSegments('abc', [])).toEqual([{ text: 'abc', match: false }])
  })
})

describe('search state', () => {
  it('round-trips URL params', () => {
    const params = toSearchParams({
      q: 'ielts',
      mode: 'keyword',
      types: ['pdf', 'png'],
      collection: 'c1',
      range: '30d',
      sort: 'newest',
    })
    const state = parseSearchParams(params)
    expect(state).toEqual({
      q: 'ielts',
      mode: 'keyword',
      types: ['pdf', 'png'],
      collection: 'c1',
      range: '30d',
      sort: 'newest',
    })
    expect(parseSearchParams(new URLSearchParams('mode=bogus&sort=x')).mode).toBeNull()
  })
  it('maps state to API filters', () => {
    const now = new Date('2026-01-31T00:00:00Z')
    const filters = toApiFilters(
      { q: 'x', mode: null, types: ['pdf'], collection: 'c1', range: '7d', sort: 'relevance' },
      now,
    )
    expect(filters).toEqual({
      file_types: ['pdf'],
      collection_id: 'c1',
      modified_after: '2026-01-24T00:00:00.000Z',
    })
  })
  it('builds viewer deep links', () => {
    expect(
      viewerLink('d1', { page_number: 4, sheet_name: null, row_start: null }, { q: 'ielts' }),
    ).toBe('/documents/d1?page=4&q=ielts')
    expect(viewerLink('d1', { page_number: null, sheet_name: 'S 1', row_start: 7 })).toBe(
      '/documents/d1?sheet=S+1&row=7',
    )
  })
})

describe('validateFile', () => {
  it('checks extension, emptiness and size', () => {
    expect(validateFile({ name: 'a.pdf', size: 10 }, 50).ok).toBe(true)
    expect(validateFile({ name: 'a.exe', size: 10 }, 50).reason).toMatch(/not supported/)
    expect(validateFile({ name: 'a.txt', size: 0 }, 50).reason).toMatch(/empty/)
    expect(validateFile({ name: 'a.txt', size: 51 * 1024 * 1024 }, 50).reason).toMatch(/50 MB/)
  })
})
