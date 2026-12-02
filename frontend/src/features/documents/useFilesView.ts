import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useDebounced } from '../../hooks/useDebounced'
import { useSelection } from '../../hooks/useSelection'
import type { DocumentListParams } from '../../services/endpoints'
import { PAGE_SIZE, TYPE_FILTERS } from './files-options'
import type { SortOrder } from './files-options'

/** Filter / sort / pagination / selection state of the My Files page. */
export function useFilesView() {
  const [searchParams, setSearchParams] = useSearchParams()
  const collectionId = searchParams.get('collection') ?? ''
  const [search, setSearch] = useState('')
  const [type, setType] = useState('')
  const [sort, setSort] = useState<SortOrder>('newest')
  const [page, setPage] = useState(1)
  const selection = useSelection<string>()
  const filenameQuery = useDebounced(search.trim(), 300)

  const resetView = () => {
    setPage(1)
    selection.clear()
  }

  const params: DocumentListParams = {
    q: filenameQuery || undefined,
    types: TYPE_FILTERS.find((typeFilter) => typeFilter.value === type)?.types,
    collection_id: collectionId || undefined,
    sort,
    page,
    page_size: PAGE_SIZE,
  }

  return {
    params,
    page,
    selection,
    search,
    type,
    sort,
    collectionId,
    filtersActive: Boolean(filenameQuery || type || collectionId),
    changeSearch: (value: string) => {
      setSearch(value)
      resetView()
    },
    changeType: (value: string) => {
      setType(value)
      resetView()
    },
    changeSort: (value: SortOrder) => {
      setSort(value)
      resetView()
    },
    changeCollection: (value: string) => {
      const next = new URLSearchParams(searchParams)
      if (value) next.set('collection', value)
      else next.delete('collection')
      setSearchParams(next, { replace: true })
      resetView()
    },
    clearFilters: () => {
      setSearch('')
      setType('')
      setSearchParams({}, { replace: true })
      resetView()
    },
    changePage: (next: number) => {
      setPage(next)
      selection.clear()
    },
    stepBackToLastPage: (lastPage: number) => setPage(Math.max(1, lastPage)),
  }
}
