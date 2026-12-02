import { useEffect, useId, useMemo, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { Button } from '../../components/common/Button'
import type { AnswerResponse } from '../../types/api'
import { formatMs } from '../../utils/format'
import { AnswerText } from './AnswerText'
import { SourceItem, sourceElementId } from './SourceItem'
import s from './search.module.css'

type Tab = 'answer' | 'sources'

interface AnswerBodyProps {
  data: AnswerResponse
  query: string
}

/** Generated answer and its evidence, as two keyboard-navigable tabs. */
export function AnswerBody({ data: answerResponse, query }: AnswerBodyProps) {
  const [tab, setTab] = useState<Tab>('answer')
  const [activeSource, setActiveSource] = useState<string | null>(null)
  const baseId = useId()
  const knownIds = useMemo(
    () => new Set(answerResponse.citations.map((citation) => citation.citation_id)),
    [answerResponse.citations],
  )

  useEffect(() => {
    if (tab === 'sources' && activeSource) {
      document.getElementById(sourceElementId(activeSource))?.scrollIntoView?.({
        block: 'center',
        behavior: 'smooth',
      })
    }
  }, [tab, activeSource])

  const cite = (id: string) => {
    setActiveSource(id)
    setTab('sources')
  }

  const onTabKey = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
      const next: Tab = tab === 'answer' ? 'sources' : 'answer'
      setTab(next)
      document.getElementById(`${baseId}-tab-${next}`)?.focus()
    }
  }

  const tabButton = (id: Tab, label: string) => (
    <button
      type="button"
      role="tab"
      id={`${baseId}-tab-${id}`}
      aria-selected={tab === id}
      aria-controls={`${baseId}-panel-${id}`}
      tabIndex={tab === id ? 0 : -1}
      className={`${s.tab} ${tab === id ? s.tabActive : ''}`}
      onClick={() => setTab(id)}
      onKeyDown={onTabKey}
    >
      {label}
    </button>
  )

  return (
    <>
      <div className={s.tabs} role="tablist" aria-label="Answer views">
        {tabButton('answer', 'Answer')}
        {tabButton('sources', `Sources (${answerResponse.citations.length})`)}
      </div>

      {tab === 'answer' ? (
        <div
          role="tabpanel"
          id={`${baseId}-panel-answer`}
          aria-labelledby={`${baseId}-tab-answer`}
          className={s.stack}
        >
          {answerResponse.status === 'insufficient_evidence' || !answerResponse.answer ? (
            <div className={s.notice} role="status">
              <strong>Not enough evidence</strong>
              Your files don&apos;t contain enough information to answer this question, so no answer
              was generated. Try rephrasing, or check the retrieved sources.
            </div>
          ) : (
            <p className={s.answerText}>
              <AnswerText text={answerResponse.answer} knownIds={knownIds} onCite={cite} />
            </p>
          )}
          <p className={s.answerMeta}>
            <span>Answered by {answerResponse.model}</span>
            <span>Retrieval {formatMs(answerResponse.retrieval.latency_ms)}</span>
            <span>Generation {formatMs(answerResponse.generation_latency_ms)}</span>
            <span>
              {answerResponse.retrieval.candidate_count} candidate passages ·{' '}
              {answerResponse.retrieval.mode} search
            </span>
          </p>
          {answerResponse.warnings.map((warning) => (
            <div key={warning} className={s.notice} role="status">
              {warning}
            </div>
          ))}
          {answerResponse.citations.length > 0 && (
            <div>
              <Button variant="ghost" size="sm" onClick={() => setTab('sources')}>
                Inspect sources ({answerResponse.citations.length})
              </Button>
            </div>
          )}
        </div>
      ) : (
        <div
          role="tabpanel"
          id={`${baseId}-panel-sources`}
          aria-labelledby={`${baseId}-tab-sources`}
          className={s.stack}
        >
          <p className={s.answerMeta}>
            Evidence retrieved from your files. The answer above is generated from these passages.
          </p>
          {answerResponse.citations.length === 0 ? (
            <p className="muted">No supporting passages were retrieved.</p>
          ) : (
            <ul className={s.sources}>
              {answerResponse.citations.map((citation) => (
                <SourceItem
                  key={citation.citation_id}
                  citation={citation}
                  active={citation.citation_id === activeSource}
                  query={query}
                />
              ))}
            </ul>
          )}
        </div>
      )}
    </>
  )
}
