import { keepPreviousData, useInfiniteQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { queryKeys } from '../../hooks/queries'
import { searchApi } from '../../services/endpoints'
import type { SearchMode } from '../../types/api'
import { toApiFilters } from '../../utils/search-state'
import type { SearchState } from '../../utils/search-state'
import { sameCounts } from './search-options'

interface SearchResultsOptions {
  state: SearchState
  mode: SearchMode | undefined
  limit: number
  /** False while the settings (default mode / limit) are still loading. */
  ready: boolean
}

/** Paged search results plus the file-type facet counts seen for the current query. */
export function useSearchResults({ state, mode, limit, ready }: SearchResultsOptions) {
  const hasQuery = state.q.trim() !== ''

  const search = useInfiniteQuery({
    queryKey: queryKeys.searchResults(
      state.q,
      mode,
      limit,
      state.types,
      state.collection,
      state.range,
      state.sort,
    ),
    enabled: hasQuery && ready,
    initialPageParam: 0,
    queryFn: ({ pageParam }) =>
      searchApi.search({
        query: state.q,
        mode,
        limit,
        offset: pageParam,
        sort: state.sort,
        filters: toApiFilters(state),
      }),
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((loadedCount, page) => loadedCount + page.results.length, 0)
      return last.results.length > 0 && loaded < last.total ? loaded : undefined
    },
    placeholderData: keepPreviousData,
    retry: false,
  })

  const firstPage = search.data?.pages[0]
  const lastPage = search.data?.pages[search.data.pages.length - 1]
  const showingPrevious = search.isPlaceholderData

  // Remember file types seen for this query so selected/unselected types stay listed.
  const [known, setKnown] = useState<{ q: string; counts: Record<string, number> }>({
    q: '',
    counts: {},
  })
  const facetTypes = !showingPrevious ? firstPage?.facets.file_types : undefined
  if (facetTypes) {
    const base = known.q === state.q ? known.counts : {}
    const merged = { ...base, ...facetTypes }
    if (known.q !== state.q || !sameCounts(merged, known.counts)) {
      setKnown({ q: state.q, counts: merged })
    }
  }

  return {
    search,
    hasQuery,
    firstPage,
    lastPage,
    showingPrevious,
    results: search.data?.pages.flatMap((page) => page.results) ?? [],
    warnings: [...new Set(search.data?.pages.flatMap((page) => page.warnings) ?? [])],
    typeCounts: hasQuery ? { ...(known.q === state.q ? known.counts : {}), ...facetTypes } : {},
  }
}

export type SearchResultsModel = ReturnType<typeof useSearchResults>
