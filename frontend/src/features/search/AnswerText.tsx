import { Fragment } from 'react'
import { splitAnswer } from './answer-markers'
import s from './search.module.css'

interface AnswerTextProps {
  text: string
  /** Citation ids that exist in the response; unknown markers render as plain text. */
  knownIds: ReadonlySet<string>
  onCite: (id: string) => void
}

/** Answer text where known `[S1]` markers become buttons that reveal the source. */
export function AnswerText({ text, knownIds, onCite }: AnswerTextProps) {
  return (
    <>
      {splitAnswer(text).map((segment, i) =>
        segment.kind === 'text' ? (
          <Fragment key={i}>{segment.text}</Fragment>
        ) : (
          <Fragment key={i}>
            {segment.ids.map((id) =>
              knownIds.has(id) ? (
                <button
                  key={id}
                  type="button"
                  className={s.chip}
                  aria-label={`Show source ${id}`}
                  onClick={() => onCite(id)}
                >
                  {id}
                </button>
              ) : (
                <span key={id}>[{id}]</span>
              ),
            )}
          </Fragment>
        ),
      )}
    </>
  )
}
