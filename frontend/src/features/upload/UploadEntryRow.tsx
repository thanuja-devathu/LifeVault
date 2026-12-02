import { Button } from '../../components/common/Button'
import { FileTypeIcon } from '../../components/common/FileBadges'
import { extensionOf } from '../../utils/files'
import { formatBytes } from '../../utils/format'
import { EntryStatus } from './EntryStatus'
import type { EntryActions } from './EntryStatus'
import type { UploadEntry } from './upload-types'
import s from './upload.module.css'

interface UploadEntryRowProps extends EntryActions {
  entry: UploadEntry
  autoIndex: boolean
  onRemove: () => void
}

export function UploadEntryRow({ onRemove, ...status }: UploadEntryRowProps) {
  const { entry } = status
  return (
    <li className={s.row} data-phase={entry.phase}>
      <FileTypeIcon extension={extensionOf(entry.file.name)} />
      <div className={s.rowMain}>
        <div className={s.rowTitle}>
          <span className={s.fileName} title={entry.file.name}>
            {entry.file.name}
          </span>
          <span className="muted">{formatBytes(entry.file.size)}</span>
        </div>
        <div className={s.rowStatus}>
          <EntryStatus {...status} />
        </div>
      </div>
      <Button
        size="icon"
        variant="ghost"
        aria-label={`Remove ${entry.file.name}`}
        disabled={entry.phase === 'uploading'}
        onClick={onRemove}
      >
        ✕
      </Button>
    </li>
  )
}
