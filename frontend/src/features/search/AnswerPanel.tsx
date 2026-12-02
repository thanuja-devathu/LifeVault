import { useId } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Button } from '../../components/common/Button'
import { ErrorState, Spinner } from '../../components/feedback/feedback'
import { queryKeys } from '../../hooks/queries'
import { ApiError } from '../../services/api-client'
import { searchApi } from '../../services/endpoints'
import type { SearchMode } from '../../types/api'
import { toApiFilters } from '../../utils/search-state'
import type { SearchState } from '../../utils/search-state'
import { AnswerBody } from './AnswerBody'
import s from './search.module.css'

const LLM_MESSAGES: Record<string, string> = {
  LLM_UNAVAILABLE:
    'The local language model service (Ollama) is not running, so an answer cannot be generated.',
  LLM_MODEL_MISSING:
    'The configured local language model is not installed in Ollama, so an answer cannot be generated.',
  LLM_TIMEOUT:
    'The local language model took too long to respond. It may still be loading — try again in a moment.',
}

interface AnswerPanelProps {
  state: SearchState
  mode: SearchMode | undefined
  requestId: string
  startRequest: boolean
  waitingForSettings: boolean
  expanded: boolean
  onToggle: () => void
}

export function AnswerPanel({
  state,
  mode,
  requestId,
  startRequest,
  waitingForSettings,
  expanded,
  onToggle,
}: AnswerPanelProps) {
  const contentId = useId()
  const query = useQuery({
    queryKey: queryKeys.answer(requestId),
    queryFn: () => searchApi.answer({ question: state.q, mode, filters: toApiFilters(state) }),
    retry: false,
    enabled: startRequest,
    gcTime: 30 * 60 * 1000,
    staleTime: Infinity,
  })

  const error = query.error
  const llmCode =
    error instanceof ApiError && Object.hasOwn(LLM_MESSAGES, error.code) ? error.code : null

  return (
    <section className={s.answer} aria-label="AI answer">
      <div className={s.answerHead}>
        <h2>Answer</h2>
        <Button
          variant="ghost"
          size="sm"
          aria-expanded={expanded}
          aria-controls={contentId}
          onClick={onToggle}
        >
          {expanded ? 'Hide answer' : 'Show answer'}
        </Button>
      </div>

      <div id={contentId} hidden={!expanded}>
        {query.isPending && (query.fetchStatus !== 'idle' || waitingForSettings) && (
          <div className={s.generating} aria-live="polite">
            <Spinner />
            <span>Generating an answer with your local model… this can take a little while.</span>
          </div>
        )}

        {query.isPending && query.fetchStatus === 'idle' && !waitingForSettings && (
          <div className={s.notice} role="status">
            This answer is no longer available. Ask the question again to generate a new answer.
          </div>
        )}

        {llmCode && (
          <div className={s.notice} role="alert">
            <strong>Local AI service unavailable</strong>
            {LLM_MESSAGES[llmCode]} Your file results below are still available.{' '}
            <Link to="/settings/about">Check local service status in Settings</Link>
            <div style={{ marginTop: 10 }}>
              <Button variant="secondary" size="sm" onClick={() => void query.refetch()}>
                Try again
              </Button>
            </div>
          </div>
        )}

        {query.isError && !llmCode && (
          <ErrorState
            error={error}
            title="Could not generate an answer"
            onRetry={() => void query.refetch()}
          />
        )}

        {query.data && <AnswerBody data={query.data} query={state.q} />}
      </div>
    </section>
  )
}
