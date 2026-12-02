import { Link } from 'react-router-dom'
import { Badge } from '../../components/common/FileBadges'
import type { Citation } from '../../types/api'
import { viewerLink } from '../../utils/search-state'
import s from './search.module.css'

export const sourceElementId = (citationId: string) => `answer-source-${citationId}`

interface SourceItemProps {
  citation: Citation
  active: boolean
  query: string
}

export function SourceItem({ citation, active, query }: SourceItemProps) {
  return (
    <li
      id={sourceElementId(citation.citation_id)}
      className={`${s.source} ${active ? s.sourceActive : ''}`}
      data-active={active}
    >
      <div className={s.sourceHead}>
        <span className={s.sourceId}>{citation.citation_id}</span>
        <strong>{citation.filename}</strong>
        <span className={s.meta}>{citation.source.label}</span>
        {citation.cited && <Badge tone="success">cited</Badge>}
      </div>
      <blockquote className={s.excerpt}>{citation.excerpt}</blockquote>
      <div>
        <Link
          to={viewerLink(citation.document_id, citation.source, {
            q: query,
            chunk: citation.chunk_id,
          })}
          className={s.sourceLink}
          aria-label={`View ${citation.filename}, ${citation.source.label}`}
        >
          View
        </Link>
      </div>
    </li>
  )
}
