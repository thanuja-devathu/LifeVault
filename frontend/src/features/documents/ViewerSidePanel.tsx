import { useState } from 'react'
import type { DocumentOut } from '../../types/api'
import { DetailsPanel } from './DetailsPanel'
import { MatchesPanel } from './MatchesPanel'
import type { DocumentViewerModel } from './useDocumentViewer'
import { useReindexFile } from './useFileMutations'
import v from './viewer.module.css'

type Tab = 'details' | 'matches'
const TAB_LABELS: Record<Tab, string> = { details: 'Details', matches: 'Matches' }

interface ViewerSidePanelProps {
  doc: DocumentOut
  viewer: DocumentViewerModel
}

/** Details / in-file Matches tabs next to the preview. */
export function ViewerSidePanel({ doc, viewer }: ViewerSidePanelProps) {
  const { params } = viewer
  const [tab, setTab] = useState<Tab>(params.q ? 'matches' : 'details')
  const reindex = useReindexFile()

  return (
    <aside className={v.panel} aria-label="File information">
      <div className={v.tabs} role="tablist" aria-label="File information">
        {(Object.keys(TAB_LABELS) as Tab[]).map((tabItem) => (
          <button
            key={tabItem}
            type="button"
            role="tab"
            id={`tab-${tabItem}`}
            aria-selected={tab === tabItem}
            aria-controls={`tabpanel-${tabItem}`}
            className={`${v.tab} ${tab === tabItem ? v.tabActive : ''}`}
            onClick={() => setTab(tabItem)}
          >
            {TAB_LABELS[tabItem]}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`tabpanel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === 'details' ? (
          <DetailsPanel
            doc={doc}
            reindexing={reindex.isPending}
            onReindex={() => reindex.mutate(doc)}
          />
        ) : (
          <MatchesPanel
            documentId={doc.id}
            q={params.q}
            activeChunk={params.chunk}
            onSearch={viewer.searchWithinFile}
            onSelect={viewer.selectMatch}
          />
        )}
      </div>
    </aside>
  )
}
