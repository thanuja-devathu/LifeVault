import { useQuery } from '@tanstack/react-query'
import { isTerminalStatus } from '../../components/common/FileBadges'
import { queryKeys } from '../../hooks/queries'
import { documentsApi } from '../../services/endpoints'
import type { DocumentOut } from '../../types/api'

export const ROW_LIMIT = 200
const TABLE_EXTENSIONS = ['csv', 'xlsx']

export function useDocumentDetail(id: string, pollIntervalMs: number) {
  return useQuery({
    queryKey: queryKeys.documentDetail(id),
    queryFn: () => documentsApi.get(id),
    refetchInterval: (query) =>
      query.state.data && !isTerminalStatus(query.state.data.status) ? pollIntervalMs : false,
  })
}

interface DocumentContentOptions {
  id: string
  doc: DocumentOut | undefined
  /** URL-selected sheet and row (table files only). */
  sheet: string | null
  row: number | null
  /** Explicit row window chosen with the paging buttons; overrides `row`. */
  offset: number | null
}

/** Preview payload; waits for the document record so the key can include its indexing status. */
export function useDocumentContent({ id, doc, sheet, row, offset }: DocumentContentOptions) {
  const isTable = doc ? TABLE_EXTENSIONS.includes(doc.extension) : false
  return useQuery({
    queryKey: queryKeys.documentContent(
      id,
      doc?.status ?? null,
      isTable ? sheet : null,
      isTable ? (offset ?? `row:${row ?? ''}`) : null,
    ),
    queryFn: () =>
      documentsApi.content(
        id,
        isTable
          ? {
              sheet: sheet ?? undefined,
              row: offset == null ? (row ?? undefined) : undefined,
              offset: offset ?? undefined,
              limit: ROW_LIMIT,
            }
          : {},
      ),
    enabled: doc !== undefined,
    placeholderData: (previous) => (previous?.document.id === id ? previous : undefined),
  })
}

export function useDocumentMatches(documentId: string, query: string) {
  return useQuery({
    queryKey: queryKeys.documentMatches(documentId, query),
    queryFn: () => documentsApi.matches(documentId, query),
    enabled: query.length > 0,
  })
}
