import { useNavigate } from 'react-router-dom'
import { Button } from '../../components/common/Button'
import { Menu } from '../../components/common/Menu'
import type { DocumentOut } from '../../types/api'
import { startDownload } from './download'
import s from './files.module.css'

export interface FileActionHandlers {
  onReindex: (doc: DocumentOut) => void
  onRename: (doc: DocumentOut) => void
  onMove: (documentIds: string[]) => void
  onDelete: (docs: DocumentOut[]) => void
}

interface FileRowActionsProps extends FileActionHandlers {
  doc: DocumentOut
  reindexing: boolean
}

export function FileRowActions({
  doc,
  reindexing,
  onReindex,
  onRename,
  onMove,
  onDelete,
}: FileRowActionsProps) {
  const navigate = useNavigate()
  return (
    <div className={s.actions}>
      {doc.status === 'failed' && (
        <Button
          size="sm"
          variant="secondary"
          aria-label={`Retry indexing ${doc.original_filename}`}
          disabled={reindexing}
          onClick={() => onReindex(doc)}
        >
          Retry
        </Button>
      )}
      <Menu
        label={`Actions for ${doc.original_filename}`}
        items={[
          { label: 'Open', onSelect: () => navigate(`/documents/${doc.id}`) },
          { label: 'Download', onSelect: () => startDownload(doc.id) },
          { label: 'Rename', onSelect: () => onRename(doc) },
          { label: 'Move to collection', onSelect: () => onMove([doc.id]) },
          { label: 'Re-index', onSelect: () => onReindex(doc) },
          { label: 'Delete', danger: true, onSelect: () => onDelete([doc]) },
        ]}
      />
    </div>
  )
}
