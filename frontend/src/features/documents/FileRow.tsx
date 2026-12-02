import { Link } from 'react-router-dom'
import { Badge, FileTypeIcon, StatusBadge } from '../../components/common/FileBadges'
import type { DocumentOut } from '../../types/api'
import { fileTypeLabel, formatBytes, formatDate } from '../../utils/format'
import { FileRowActions } from './FileRowActions'
import type { FileActionHandlers } from './FileRowActions'
import s from './files.module.css'

interface FileRowProps extends FileActionHandlers {
  doc: DocumentOut
  selected: boolean
  reindexing: boolean
  onToggle: () => void
}

export function FileRow({ doc, selected, reindexing, onToggle, ...actions }: FileRowProps) {
  return (
    <tr className={selected ? s.rowSelected : undefined}>
      <td className={s.checkCol}>
        <input
          type="checkbox"
          aria-label={`Select ${doc.original_filename}`}
          checked={selected}
          onChange={onToggle}
        />
      </td>
      <td>
        <div className={s.nameCell}>
          <FileTypeIcon extension={doc.extension} />
          <div className={s.nameText}>
            <Link to={`/documents/${doc.id}`} className={s.fileLink} title={doc.original_filename}>
              {doc.original_filename}
            </Link>
            {doc.status === 'failed' && doc.error_message && (
              <div className={s.rowError}>{doc.error_message}</div>
            )}
            {doc.status === 'indexed' && doc.warnings.length > 0 && (
              <div className={s.rowWarning}>{doc.warnings[0]}</div>
            )}
          </div>
        </div>
      </td>
      <td>{fileTypeLabel(doc.extension)}</td>
      <td>{formatDate(doc.created_at)}</td>
      <td>{formatBytes(doc.file_size_bytes)}</td>
      <td>
        <div className={s.badges}>
          {doc.collections.length === 0 ? (
            <span className="muted">—</span>
          ) : (
            doc.collections.map((collection) => (
              <Badge key={collection.id}>{collection.name}</Badge>
            ))
          )}
        </div>
      </td>
      <td>
        <StatusBadge status={doc.status} />
      </td>
      <td className={s.actionsCol}>
        <FileRowActions doc={doc} reindexing={reindexing} {...actions} />
      </td>
    </tr>
  )
}
