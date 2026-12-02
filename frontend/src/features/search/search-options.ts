import type { SearchMode } from '../../types/api'
import type { SearchState, SortOrder } from '../../utils/search-state'

export const MODE_OPTIONS: { value: SearchMode; label: string }[] = [
  { value: 'keyword', label: 'Keyword' },
  { value: 'semantic', label: 'Semantic' },
  { value: 'hybrid', label: 'Hybrid' },
  { value: 'hybrid_rerank', label: 'Hybrid + Reranker' },
]

export const SORT_OPTIONS: { value: SortOrder; label: string }[] = [
  { value: 'relevance', label: 'Relevance' },
  { value: 'newest', label: 'Newest' },
  { value: 'oldest', label: 'Oldest' },
]

export const modeLabel = (mode: string) =>
  MODE_OPTIONS.find((modeOption) => modeOption.value === mode)?.label ?? mode

/** Identifies the question an answer panel belongs to (sort is irrelevant to answers). */
export const answerKey = (state: SearchState) =>
  JSON.stringify([state.q, state.mode, state.types, state.collection, state.range])

export function sameCounts(
  firstCounts: Record<string, number>,
  secondCounts: Record<string, number>,
): boolean {
  const keys = Object.keys(firstCounts)
  return (
    keys.length === Object.keys(secondCounts).length &&
    keys.every((key) => firstCounts[key] === secondCounts[key])
  )
}
