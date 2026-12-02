import { describe, expect, it } from 'vitest'
import { buildDatasetFromRows, parseDatasetJson, parseFilenameList } from './dataset-validation'
import { makeRun, method } from './test-fixtures'
import { buildChartData, computeTakeaways, defaultMethod } from './evaluation-logic'

describe('buildChartData', () => {
  it('maps real metrics per method and labels K', () => {
    const run = makeRun([
      method('hybrid', { precision_at_k: 0.8, recall_at_k: 0.9, mrr: 0.95 }),
      method('keyword', { precision_at_k: 0.4, recall_at_k: 0.5, mrr: 0.6 }),
    ])
    expect(buildChartData(run)).toEqual([
      { metric: 'Precision@5', keyword: 0.4, hybrid: 0.8 },
      { metric: 'Recall@5', keyword: 0.5, hybrid: 0.9 },
      { metric: 'MRR', keyword: 0.6, hybrid: 0.95 },
    ])
  })

  it('omits methods that were not run', () => {
    const rows = buildChartData(makeRun([method('semantic')]))
    expect(Object.keys(rows[0] ?? {})).toEqual(['metric', 'semantic'])
  })
})

describe('defaultMethod', () => {
  it('prefers hybrid, then falls back to the first method', () => {
    expect(defaultMethod(makeRun([method('keyword'), method('hybrid')]))).toBe('hybrid')
    expect(defaultMethod(makeRun([method('semantic'), method('keyword')]))).toBe('keyword')
    expect(defaultMethod(makeRun([]))).toBeNull()
  })
})

describe('computeTakeaways', () => {
  it('compares hybrid with keyword using only measured values', () => {
    const run = makeRun([
      method('keyword', { precision_at_k: 0.6, mrr: 0.5, latency_mean_ms: 10 }),
      method('hybrid', { precision_at_k: 0.78, mrr: 0.8, latency_mean_ms: 30 }),
    ])
    const text = computeTakeaways(run).join('\n')
    expect(text).toContain('Hybrid has the highest MRR (0.80)')
    expect(text).toContain(
      'Hybrid Precision@5 is 18.0 percentage points higher than Keyword (0.78 vs 0.60)',
    )
    expect(text).toContain(
      'Hybrid MRR is 30.0 percentage points higher than Keyword (0.80 vs 0.50)',
    )
    expect(text).toContain('20.0 ms slower (3.0×)')
  })

  it('reports when keyword beats hybrid', () => {
    const run = makeRun([
      method('keyword', { precision_at_k: 0.9, mrr: 0.9 }),
      method('hybrid', { precision_at_k: 0.7, mrr: 0.8 }),
    ])
    expect(computeTakeaways(run).join('\n')).toContain(
      'Keyword Precision@5 is 20.0 percentage points higher than Hybrid',
    )
  })

  it('returns nothing when no query was evaluated', () => {
    const run = makeRun([method('hybrid', { queries_evaluated: 0, queries_without_labels: 3 })])
    expect(computeTakeaways(run)).toEqual([])
  })

  it('mentions excluded unlabelled queries', () => {
    const run = makeRun([method('hybrid', { queries_without_labels: 2 })])
    expect(computeTakeaways(run).join('\n')).toContain('2 queries have no labelled relevant files')
  })

  it('does not claim a winner when methods tie', () => {
    const run = makeRun([method('keyword'), method('hybrid')])
    const text = computeTakeaways(run).join('\n')
    expect(text).toContain('All methods have the same MRR')
    expect(text).toContain('score the same on Precision@5')
  })
})

describe('parseDatasetJson', () => {
  const valid = {
    name: 'My corpus v1',
    description: 'Queries',
    queries: [
      {
        query: 'IELTS requirement',
        category: 'factual',
        relevant_filenames: ['a.pdf', ' a.pdf ', 'b.pdf'],
        filters: { file_types: ['pdf'] },
      },
    ],
  }

  it('accepts the documented format and normalises labels', () => {
    const result = parseDatasetJson(JSON.stringify(valid))
    expect(result.ok).toBe(true)
    if (result.ok) {
      expect(result.dataset.name).toBe('My corpus v1')
      expect(result.dataset.queries[0]?.relevant_filenames).toEqual(['a.pdf', 'b.pdf'])
      expect(result.dataset.queries[0]?.filters).toEqual({ file_types: ['pdf'] })
      expect(result.warnings).toEqual([])
    }
  })

  it('rejects empty input, bad JSON and wrong shapes', () => {
    expect(parseDatasetJson('  ').ok).toBe(false)
    const bad = parseDatasetJson('{oops')
    expect(bad.ok).toBe(false)
    if (!bad.ok) expect(bad.errors[0]).toMatch(/Not valid JSON/)
    const arr = parseDatasetJson('[]')
    expect(arr.ok).toBe(false)
  })

  it('reports each field problem with its path', () => {
    const result = parseDatasetJson(
      JSON.stringify({
        queries: [{ query: '' }, { query: 'ok', relevant_filenames: 'a.pdf' }, 5],
      }),
    )
    expect(result.ok).toBe(false)
    if (!result.ok) {
      expect(result.errors).toEqual(
        expect.arrayContaining([
          expect.stringContaining('"name" is required'),
          expect.stringContaining('queries[0].query is required'),
          expect.stringContaining('queries[1].relevant_filenames must be a list'),
          expect.stringContaining('queries[2] must be an object'),
        ]),
      )
    }
  })

  it('requires at least one query and warns about unlabelled ones', () => {
    expect(parseDatasetJson(JSON.stringify({ name: 'x', queries: [] })).ok).toBe(false)
    const result = parseDatasetJson(JSON.stringify({ name: 'x', queries: [{ query: 'q' }] }))
    expect(result.ok).toBe(true)
    if (result.ok) expect(result.warnings[0]).toContain('queries[0]')
  })
})

describe('form helpers', () => {
  it('splits filenames on commas and newlines', () => {
    expect(parseFilenameList('a.pdf, b.pdf\nc.docx;\n  a.pdf ')).toEqual([
      'a.pdf',
      'b.pdf',
      'c.docx',
    ])
  })

  it('builds a dataset from rows and ignores blank rows', () => {
    const result = buildDatasetFromRows('Set', '', [
      { query: 'q1', filenames: 'a.pdf, b.pdf' },
      { query: '', filenames: '' },
    ])
    expect(result).toEqual({
      ok: true,
      dataset: { name: 'Set', queries: [{ query: 'q1', relevant_filenames: ['a.pdf', 'b.pdf'] }] },
    })
  })

  it('validates name, query text and labels', () => {
    const result = buildDatasetFromRows('', '', [
      { query: 'q', filenames: '' },
      { query: '', filenames: 'a.pdf' },
    ])
    expect(result.ok).toBe(false)
    if (!result.ok) expect(result.errors).toHaveLength(3)
    expect(buildDatasetFromRows('x', '', [{ query: '', filenames: '' }]).ok).toBe(false)
  })
})
