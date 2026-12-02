import type { EvalDataset, EvalDatasetInput } from '../../types/api'

export function serializeDataset({ name, description, queries }: EvalDataset) {
  if (!queries?.length) throw new Error('The saved dataset did not include any queries.')
  const dataset: EvalDatasetInput = {
    name,
    description,
    queries: queries.map(
      ({
        query,
        category,
        notes,
        filters,
        relevant_document_ids,
        relevant_filenames,
        relevant_chunk_ids,
      }) => ({
        query,
        category,
        notes,
        filters,
        relevant_document_ids,
        relevant_filenames,
        relevant_chunk_ids,
      }),
    ),
  }
  return `${JSON.stringify(dataset, null, 2)}\n`
}

export type DatasetParseResult =
  { ok: true; dataset: EvalDatasetInput; warnings: string[] } | { ok: false; errors: string[] }

const MAX_ERRORS = 12
const MAX_QUERY_LENGTH = 500

export const DATASET_JSON_EXAMPLE = `{
  "name": "My corpus v1",
  "description": "Queries I actually ask",
  "queries": [
    {
      "query": "IELTS requirement for Georgia State University",
      "category": "factual",
      "relevant_filenames": ["Georgia_State_University_Graduate_Admissions.pdf"],
      "filters": { "file_types": ["pdf"] }
    }
  ]
}`

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function stringList(value: unknown, path: string, errors: string[]): string[] | undefined {
  if (value === undefined || value === null) return undefined
  if (!Array.isArray(value) || value.some((entry) => typeof entry !== 'string' || !entry.trim())) {
    errors.push(`${path} must be a list of non-empty strings.`)
    return undefined
  }
  return [...new Set((value as string[]).map((entry) => entry.trim()))]
}

function optionalString(value: unknown, path: string, errors: string[]): string | undefined {
  if (value === undefined || value === null) return undefined
  if (typeof value !== 'string') {
    errors.push(`${path} must be a string.`)
    return undefined
  }
  return value.trim() || undefined
}

/** Validates the documented dataset JSON (docs/retrieval-evaluation.md) before it is sent. */
export function parseDatasetJson(text: string): DatasetParseResult {
  if (!text.trim()) return { ok: false, errors: ['Paste dataset JSON or choose a .json file.'] }
  let raw: unknown
  try {
    raw = JSON.parse(text)
  } catch (error) {
    const reason = error instanceof Error ? error.message : 'invalid syntax'
    return { ok: false, errors: [`Not valid JSON: ${reason}`] }
  }
  if (!isRecord(raw)) return { ok: false, errors: ['The top level must be a JSON object.'] }

  const errors: string[] = []
  const warnings: string[] = []
  const name = typeof raw.name === 'string' ? raw.name.trim() : ''
  if (!name) errors.push('"name" is required and must be a non-empty string.')
  const description = optionalString(raw.description, '"description"', errors)

  const queries: EvalDatasetInput['queries'] = []
  if (!Array.isArray(raw.queries) || raw.queries.length === 0) {
    errors.push('"queries" must be a non-empty list.')
  } else {
    raw.queries.forEach((queryEntry: unknown, index) => {
      const at = `queries[${index}]`
      if (!isRecord(queryEntry)) {
        errors.push(`${at} must be an object.`)
        return
      }
      const query = typeof queryEntry.query === 'string' ? queryEntry.query.trim() : ''
      if (!query) errors.push(`${at}.query is required and must be non-empty text.`)
      else if (query.length > MAX_QUERY_LENGTH)
        errors.push(`${at}.query is longer than ${MAX_QUERY_LENGTH} characters.`)
      const category = optionalString(queryEntry.category, `${at}.category`, errors)
      const notes = optionalString(queryEntry.notes, `${at}.notes`, errors)
      let filters: Record<string, unknown> | undefined
      if (queryEntry.filters !== undefined && queryEntry.filters !== null) {
        if (isRecord(queryEntry.filters)) filters = queryEntry.filters
        else errors.push(`${at}.filters must be an object.`)
      }
      const relevant_filenames = stringList(
        queryEntry.relevant_filenames,
        `${at}.relevant_filenames`,
        errors,
      )
      const relevant_document_ids = stringList(
        queryEntry.relevant_document_ids,
        `${at}.relevant_document_ids`,
        errors,
      )
      const relevant_chunk_ids = stringList(
        queryEntry.relevant_chunk_ids,
        `${at}.relevant_chunk_ids`,
        errors,
      )
      const labelled =
        (relevant_filenames?.length ?? 0) +
          (relevant_document_ids?.length ?? 0) +
          (relevant_chunk_ids?.length ?? 0) >
        0
      if (!labelled && query) {
        warnings.push(`${at} has no relevant files, so it will be excluded from the metrics.`)
      }
      queries.push({
        query,
        ...(category ? { category } : {}),
        ...(notes ? { notes } : {}),
        ...(filters ? { filters } : {}),
        ...(relevant_filenames ? { relevant_filenames } : {}),
        ...(relevant_document_ids ? { relevant_document_ids } : {}),
        ...(relevant_chunk_ids ? { relevant_chunk_ids } : {}),
      })
    })
  }

  if (errors.length > 0) {
    const extra = errors.length - MAX_ERRORS
    return {
      ok: false,
      errors: extra > 0 ? [...errors.slice(0, MAX_ERRORS), `…and ${extra} more.`] : errors,
    }
  }
  return {
    ok: true,
    dataset: { name, ...(description ? { description } : {}), queries },
    warnings,
  }
}

/** Splits comma/newline/semicolon separated filenames, trimmed and de-duplicated. */
export function parseFilenameList(text: string): string[] {
  return [
    ...new Set(
      text
        .split(/[,;\n]/)
        .map((part) => part.trim())
        .filter(Boolean),
    ),
  ]
}

export interface DatasetFormRow {
  query: string
  filenames: string
}

export type DatasetFormResult =
  { ok: true; dataset: EvalDatasetInput } | { ok: false; errors: string[] }

export function buildDatasetFromRows(
  name: string,
  description: string,
  rows: DatasetFormRow[],
): DatasetFormResult {
  const errors: string[] = []
  if (!name.trim()) errors.push('Enter a dataset name.')
  const queries: EvalDatasetInput['queries'] = []
  rows.forEach((row, index) => {
    const query = row.query.trim()
    const names = parseFilenameList(row.filenames)
    if (!query && names.length === 0) return
    if (!query) {
      errors.push(`Row ${index + 1}: enter the query text.`)
      return
    }
    if (query.length > MAX_QUERY_LENGTH) {
      errors.push(`Row ${index + 1}: query is longer than ${MAX_QUERY_LENGTH} characters.`)
      return
    }
    if (names.length === 0) {
      errors.push(`Row ${index + 1}: list at least one relevant filename.`)
      return
    }
    queries.push({ query, relevant_filenames: names })
  })
  if (queries.length === 0 && errors.length === 0) errors.push('Add at least one labelled query.')
  if (errors.length > 0) return { ok: false, errors }
  return {
    ok: true,
    dataset: {
      name: name.trim(),
      ...(description.trim() ? { description: description.trim() } : {}),
      queries,
    },
  }
}
