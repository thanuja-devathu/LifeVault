import { Link } from 'react-router-dom'
import { Button } from '../../components/common/Button'
import { EmptyState, ErrorState, Notice, SkeletonRows } from '../../components/feedback/feedback'
import { ApiError } from '../../services/api-client'
import type { SearchMode } from '../../types/api'
import { formatMs, pluralize } from '../../utils/format'
import type { SearchState, SortOrder } from '../../utils/search-state'
import { ResultCard } from './ResultCard'
import { SORT_OPTIONS, modeLabel } from './search-options'
import type { SearchResultsModel } from './useSearchResults'
import s from './search.module.css'

interface SearchResultsProps {
  model: SearchResultsModel
  state: SearchState
  requestedMode: SearchMode | undefined
  onSortChange: (sort: SortOrder) => void
}

/** Results region: empty / loading / error / results states. */
export function SearchResults({ model, state, requestedMode, onSortChange }: SearchResultsProps) {
  const { search, hasQuery, firstPage, lastPage, results, warnings, showingPrevious } = model
  const requestedModeDiffers = firstPage && requestedMode && firstPage.mode !== requestedMode

  return (
    <section className={s.results} aria-label="Search results" aria-busy={search.isFetching}>
      {!hasQuery && (
        <EmptyState title="Search your files">
          Type a question or a few keywords above. LifeVault finds exact matches and passages with a
          similar meaning across your indexed files.
        </EmptyState>
      )}

      {hasQuery && search.isPending && <SkeletonRows rows={4} height={104} />}

      {hasQuery && search.isError && (
        <>
          <ErrorState
            error={search.error}
            title="Search failed"
            onRetry={() => void search.refetch()}
          />
          {search.error instanceof ApiError && search.error.code === 'SEARCH_NOT_READY' && (
            <p style={{ textAlign: 'center' }}>
              The search index is not ready yet.{' '}
              <Link to="/settings/indexing">Open Settings → Indexing</Link>
            </p>
          )}
        </>
      )}

      {hasQuery && firstPage && lastPage && (
        <>
          <div className={s.resultsHead}>
            <p className={s.summary} role="status" aria-live="polite">
              <strong>{pluralize(lastPage.total, 'result')}</strong> found (
              {formatMs(firstPage.latency_ms)}) · {modeLabel(firstPage.mode)}
            </p>
            <label className={s.inlineField}>
              Sort
              <select
                className={s.select}
                value={state.sort}
                onChange={(event) => onSortChange(event.target.value as SortOrder)}
              >
                {SORT_OPTIONS.map((sortOption) => (
                  <option key={sortOption.value} value={sortOption.value}>
                    {sortOption.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {requestedModeDiffers && (
            <Notice>
              Showing {modeLabel(firstPage.mode)} results — {modeLabel(requestedMode)} was not
              available.
            </Notice>
          )}
          {warnings.map((warning) => (
            <Notice key={warning}>{warning}</Notice>
          ))}

          {results.length === 0 ? (
            <EmptyState title={`No results for “${state.q}”`}>
              Try different keywords, switch the search mode, or remove some filters.
            </EmptyState>
          ) : (
            <ul className={`${s.list} ${showingPrevious ? s.resultsBusy : ''}`}>
              {results.map((result) => (
                <ResultCard
                  key={`${result.document_id}:${result.chunk_id}`}
                  result={result}
                  query={state.q}
                />
              ))}
            </ul>
          )}

          {search.hasNextPage && (
            <div className={s.loadMore}>
              <Button
                variant="secondary"
                loading={search.isFetchingNextPage}
                onClick={() => void search.fetchNextPage()}
              >
                Load more ({results.length} of {lastPage.total})
              </Button>
            </div>
          )}
        </>
      )}
    </section>
  )
}
