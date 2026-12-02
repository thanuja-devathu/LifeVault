import { Link } from 'react-router-dom'
import ui from '../../components/common/ui.module.css'
import { Button } from '../../components/common/Button'
import { FileTypeIcon } from '../../components/common/FileBadges'
import { fileUrl } from '../../services/api-client'
import type { DocumentOut } from '../../types/api'
import { fileTypeLabel, formatBytes, formatDateTime, pluralize } from '../../utils/format'
import v from './viewer.module.css'

interface ViewerHeaderProps {
  doc: DocumentOut
  onBack: () => void
}

/** Breadcrumb, title / metadata line and download actions. */
export function ViewerHeader({ doc, onBack }: ViewerHeaderProps) {
  const meta = [
    fileTypeLabel(doc.extension),
    formatBytes(doc.file_size_bytes),
    doc.page_count != null ? pluralize(doc.page_count, 'page') : null,
    `Modified ${formatDateTime(doc.modified_at)}`,
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <>
      <nav className={v.back} aria-label="Breadcrumb">
        <Button variant="ghost" size="sm" onClick={onBack}>
          ← Back
        </Button>
        <Link to="/files">My Files</Link>
        <span aria-hidden="true">/</span>
        <span className={v.crumbCurrent}>{doc.original_filename}</span>
      </nav>

      <header className={v.header}>
        <FileTypeIcon extension={doc.extension} />
        <div className={v.headerText}>
          <h1 className={v.title} title={doc.original_filename}>
            {doc.original_filename}
          </h1>
          <p className={v.meta}>{meta}</p>
        </div>
        <div className={v.headerActions}>
          <a href={fileUrl(doc.id, 'download')} download className={`${ui.btn} ${ui.secondary}`}>
            Download original
          </a>
          {doc.can_preview_native && (
            <a
              href={fileUrl(doc.id, 'file')}
              target="_blank"
              rel="noopener noreferrer"
              className={`${ui.btn} ${ui.secondary}`}
            >
              Open original
            </a>
          )}
        </div>
      </header>
    </>
  )
}
