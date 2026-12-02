import { useMemo, useState } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { queryKeys, useCollections, useSettings } from '../../hooks/queries'
import { parseSearchParams, toSearchParams } from '../../utils/search-state'
import type { SearchState } from '../../utils/search-state'
import { AnswerPanel } from './AnswerPanel'
import { FiltersPanel } from './FiltersPanel'
import { SearchBox } from './SearchBox'
import { SearchModeSelect } from './SearchModeSelect'
import { SearchResults } from './SearchResults'
import { answerKey } from './search-options'
import { useSearchResults } from './useSearchResults'
import s from './search.module.css'

let nextAnswerRequest = 0

export function SearchPage() {
  const [params, setParams] = useSearchParams()
  const location = useLocation()
  const state = useMemo(() => parseSearchParams(params), [params])
  const settings = useSettings()
  const collections = useCollections()
  const queryClient = useQueryClient()

  const [draft, setDraft] = useState(state.q)
  const [syncedQ, setSyncedQ] = useState(state.q)
  if (syncedQ !== state.q) {
    setSyncedQ(state.q)
    setDraft(state.q)
  }

  const [startedRequest, setStartedRequest] = useState<string | null>(null)
  const [answerExpanded, setAnswerExpanded] = useState(true)
  const historyState: unknown = location.state
  const answerEntry =
    historyState && typeof historyState === 'object' && 'answer' in historyState
      ? historyState.answer
      : null
  const requestedAnswer =
    answerEntry &&
    typeof answerEntry === 'object' &&
    'key' in answerEntry &&
    typeof answerEntry.key === 'string' &&
    'requestId' in answerEntry &&
    typeof answerEntry.requestId === 'string' &&
    answerEntry.key === answerKey(state)
      ? { key: answerEntry.key, requestId: answerEntry.requestId }
      : null

  const mode = state.mode ?? settings.data?.general.default_search_mode
  const results = useSearchResults({
    state,
    mode,
    limit: settings.data?.general.default_result_limit ?? 10,
    ready: !settings.isPending,
  })

  const apply = (next: SearchState, replace = false) =>
    setParams(toSearchParams(next), {
      replace,
      state: requestedAnswer?.key === answerKey(next) ? { answer: requestedAnswer } : null,
    })
  const patch = (change: Partial<SearchState>) => apply({ ...state, ...change }, true)

  const submit = (query: string) => {
    const trimmedQuery = query.trim()
    apply({ ...state, q: trimmedQuery })
    if (trimmedQuery) void queryClient.invalidateQueries({ queryKey: queryKeys.searchHistory })
  }

  const clear = () => {
    setDraft('')
    apply({ ...state, q: '' })
  }

  const ask = () => {
    const next = { ...state, q: draft.trim() }
    const requestId = `${Date.now()}-${++nextAnswerRequest}`
    setStartedRequest(requestId)
    setAnswerExpanded(true)
    setParams(toSearchParams(next), {
      state: { answer: { key: answerKey(next), requestId } },
    })
  }

  return (
    <div className={s.page}>
      <h1 className="sr-only">Search</h1>

      <SearchBox value={draft} onChange={setDraft} onSubmit={submit} onClear={clear} onAsk={ask} />

      <SearchModeSelect
        mode={mode}
        rerankerEnabled={settings.data?.indexing.reranker_enabled ?? false}
        settingsLoaded={settings.isSuccess}
        onChange={(next) => patch({ mode: next })}
      />

      {requestedAnswer && (
        <AnswerPanel
          key={requestedAnswer.requestId}
          state={state}
          mode={mode}
          requestId={requestedAnswer.requestId}
          startRequest={startedRequest === requestedAnswer.requestId && !settings.isPending}
          waitingForSettings={startedRequest === requestedAnswer.requestId && settings.isPending}
          expanded={answerExpanded}
          onToggle={() => setAnswerExpanded((expanded) => !expanded)}
        />
      )}

      <div className={s.layout}>
        <FiltersPanel
          state={state}
          fileTypes={results.typeCounts}
          collections={collections.data ?? []}
          onChange={patch}
        />
        <SearchResults
          model={results}
          state={state}
          requestedMode={mode}
          onSortChange={(sort) => patch({ sort })}
        />
      </div>
    </div>
  )
}
