import { Button } from '../../components/common/Button'
import { StageStepper } from './StageStepper'
import type { UploadEntry } from './upload-types'
import s from './upload.module.css'

export interface EntryActions {
  onSkip: () => void
  onReplace: () => void
  onRetry: () => void
}

interface EntryStatusProps extends EntryActions {
  entry: UploadEntry
  autoIndex: boolean
}

/** Per-phase status line (and phase-specific actions) of one queued file. */
export function EntryStatus({ entry, autoIndex, onSkip, onReplace, onRetry }: EntryStatusProps) {
  switch (entry.phase) {
    case 'selected':
      return <span className="muted">Ready to upload</span>
    case 'invalid':
      return <span className={s.error}>Not uploaded — {entry.reason ?? 'unsupported file'}</span>
    case 'uploading':
      return (
        <div className={s.stageWrap}>
          <span className={s.stageName}>Uploading…</span>
          <div className={`${s.bar} ${s.indeterminate}`} aria-hidden="true">
            <div className={s.barFill} />
          </div>
        </div>
      )
    case 'processing':
      if (!autoIndex && (entry.stage ?? 'queued') === 'queued') {
        return <span className="muted">Queued — waiting to be indexed from My Files</span>
      }
      return <StageStepper entry={entry} />
    case 'duplicate':
      return (
        <div className={s.duplicate}>
          <span>
            Already indexed as{' '}
            <strong>{entry.duplicateOf?.original_filename ?? 'an existing file'}</strong>
          </span>
          <span className={s.rowActions}>
            <Button size="sm" variant="secondary" onClick={onSkip}>
              Skip
            </Button>
            <Button size="sm" onClick={onReplace}>
              Replace
            </Button>
          </span>
        </div>
      )
    case 'skipped':
      return (
        <span className="muted">
          Skipped — already indexed as {entry.duplicateOf?.original_filename ?? 'an existing file'}
        </span>
      )
    case 'rejected':
      return <span className={s.error}>Rejected — {entry.reason}</span>
    case 'error':
      return (
        <span className={s.error}>
          Upload failed — {entry.reason}. It will be tried again on the next upload.
        </span>
      )
    case 'indexed':
      return <span className={s.success}>Indexed</span>
    case 'failed':
      return (
        <div className={s.duplicate}>
          <span className={s.error}>Failed — {entry.reason ?? 'indexing failed'}</span>
          <Button size="sm" variant="secondary" onClick={onRetry}>
            Retry
          </Button>
        </div>
      )
  }
}
