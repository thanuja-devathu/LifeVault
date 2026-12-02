import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useEffect, useMemo, useRef } from 'react'
import { isTerminalStatus } from '../../components/common/FileBadges'
import { useInvalidate } from '../../hooks/invalidation'
import { queryKeys } from '../../hooks/queries'
import { documentsApi } from '../../services/endpoints'
import type { DocumentListParams } from '../../services/endpoints'
import type { DocumentOut } from '../../types/api'
import { PAGE_SIZE } from './files-options'

const COUNTER_KEYS = [queryKeys.dashboard, queryKeys.collections]
const NO_FILES: DocumentOut[] = []

interface FilesQueryOptions {
  params: DocumentListParams
  page: number
  pollIntervalMs: number
  onPageEmptied: (lastPage: number) => void
}

/** Paged file list that polls while any visible file is still being indexed. */
export function useFilesQuery({ params, page, pollIntervalMs, onPageEmptied }: FilesQueryOptions) {
  const refreshCounters = useInvalidate(COUNTER_KEYS)
  const list = useQuery({
    queryKey: queryKeys.documentList(params),
    queryFn: () => documentsApi.list(params),
    placeholderData: keepPreviousData,
    refetchInterval: (query) =>
      query.state.data?.items.some((doc) => !isTerminalStatus(doc.status)) ? pollIntervalMs : false,
  })

  const items = useMemo(() => list.data?.items ?? NO_FILES, [list.data])
  const total = list.data?.total ?? 0

  // Refresh dashboard counters once the visible files stop changing.
  const hadActive = useRef(false)
  const hasActive = items.some((doc) => !isTerminalStatus(doc.status))
  useEffect(() => {
    if (hadActive.current && !hasActive) void refreshCounters()
    hadActive.current = hasActive
  }, [hasActive, refreshCounters])

  // Step back if the current page emptied out (e.g. after deleting its last rows).
  useEffect(() => {
    if (list.data && list.data.items.length === 0 && page > 1 && !list.isPlaceholderData) {
      onPageEmptied(Math.ceil(list.data.total / PAGE_SIZE))
    }
  }, [list.data, list.isPlaceholderData, page, onPageEmptied])

  return { list, items, total }
}
