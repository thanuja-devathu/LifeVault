import { useState } from 'react'
import { Button } from '../../components/common/Button'
import { Badge } from '../../components/common/FileBadges'
import { TextInput } from '../../components/common/Form'
import { Highlighted } from '../../components/common/Highlighted'
import { ErrorState, SkeletonRows } from '../../components/feedback/feedback'
import type { DocumentMatch } from '../../types/api'
import { queryTerms } from './locator'
import { useDocumentMatches } from './useDocumentQueries'
import v from './viewer.module.css'

interface MatchesPanelProps {
  documentId: string
  q: string
  activeChunk: string | null
  onSearch: (query: string) => void
  onSelect: (match: DocumentMatch) => void
}

export function MatchesPanel({
  documentId,
  q: query,
  activeChunk,
  onSearch,
  onSelect,
}: MatchesPanelProps) {
  const [draft, setDraft] = useState(query)
  const [syncedQ, setSyncedQ] = useState(query)
  if (syncedQ !== query) {
    setSyncedQ(query)
    setDraft(query)
  }

  const matches = useDocumentMatches(documentId, query)
  const terms = queryTerms(query)

  return (
    <div className={v.matches}>
      <form
        className={v.searchForm}
        role="search"
        onSubmit={(event) => {
          event.preventDefault()
          onSearch(draft.trim())
        }}
      >
        <TextInput
          type="search"
          placeholder="Search within this file…"
          aria-label="Search within this file"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
        />
        <Button type="submit" size="sm" disabled={draft.trim().length === 0}>
          Search
        </Button>
      </form>

      {query.length === 0 ? (
        <p className="muted">Enter a search to list the passages in this file that match it.</p>
      ) : matches.isPending ? (
        <SkeletonRows rows={3} height={64} />
      ) : matches.isError ? (
        <ErrorState
          error={matches.error}
          title="Could not search this file"
          onRetry={() => void matches.refetch()}
        />
      ) : matches.data.items.length === 0 ? (
        <p className="muted">No passages in this file match “{query}”.</p>
      ) : (
        <ul key={query} className={v.matchList} aria-label="Matches">
          {matches.data.items.map((documentMatch) => (
            <li key={documentMatch.chunk_id}>
              <button
                type="button"
                className={`${v.match} ${documentMatch.chunk_id === activeChunk ? v.matchActive : ''}`}
                onClick={() => onSelect(documentMatch)}
              >
                <span className={v.matchLabel}>
                  {documentMatch.source.label}
                  {documentMatch.source.ocr && <Badge tone="muted">OCR</Badge>}
                </span>
                <span className={v.snippet}>
                  <Highlighted text={documentMatch.snippet} terms={terms} />
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
