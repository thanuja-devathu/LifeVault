import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, FileTypeIcon } from '../../components/common/FileBadges'
import { Highlighted } from '../../components/common/Highlighted'
import type { SearchResult } from '../../types/api'
import { fileTypeLabel, formatBytes, formatDate } from '../../utils/format'
import { viewerLink } from '../../utils/search-state'
import s from './search.module.css'

function formatScore(score: number): string {
  return Math.abs(score) >= 1 ? score.toFixed(2) : score.toFixed(3)
}

export function ResultCard({ result, query }: { result: SearchResult; query: string }) {
  const [expanded, setExpanded] = useState(false)
  const link = viewerLink(result.document_id, result.source, { q: query, chunk: result.chunk_id })
  const extra = result.matches.filter((match) => match.chunk_id !== result.chunk_id)

  return (
    <li className={s.card}>
      <FileTypeIcon extension={result.extension} />
      <div className={s.cardBody}>
        <div className={s.cardHead}>
          <Link to={link} className={s.fileLink}>
            {result.filename}
          </Link>
          {result.score != null && (
            <span className={s.score} title="Ranking score, not a probability">
              {result.score_label ?? 'Score'}: {formatScore(result.score)}
            </span>
          )}
        </div>
        <div className={s.meta}>
          <span>{fileTypeLabel(result.extension)}</span>
          <span>{formatBytes(result.file_size_bytes)}</span>
          <span>Modified {formatDate(result.modified_at)}</span>
        </div>
        <p className={s.snippet}>
          <Highlighted text={result.snippet} terms={result.highlight_terms} />
        </p>
        <div className={s.cardFoot}>
          <Link to={link} className={s.sourceLink}>
            {result.source.label}
          </Link>
          {extra.length > 0 && (
            <button
              type="button"
              className={s.moreBtn}
              aria-expanded={expanded}
              onClick={() => setExpanded((wasExpanded) => !wasExpanded)}
            >
              {expanded ? 'Hide matches' : `More matches in this file (${extra.length})`}
            </button>
          )}
          {result.collections.length > 0 && (
            <span className={s.badges}>
              {result.collections.map((collection) => (
                <Badge key={collection.id} tone="muted">
                  {collection.name}
                </Badge>
              ))}
            </span>
          )}
        </div>
        {extra.length > 0 && expanded && (
          <ul className={s.matches} aria-label="More matches in this file">
            {extra.map((searchMatch) => (
              <li key={searchMatch.chunk_id}>
                <p className={s.matchText}>
                  <Highlighted text={searchMatch.snippet} terms={result.highlight_terms} />
                </p>
                <Link
                  to={viewerLink(result.document_id, searchMatch.source, {
                    q: query,
                    chunk: searchMatch.chunk_id,
                  })}
                  className={s.sourceLink}
                >
                  {searchMatch.source.label}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </li>
  )
}
