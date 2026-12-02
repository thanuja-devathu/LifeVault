import { Link } from 'react-router-dom'
import { Button } from '../../components/common/Button'
import { Card } from '../../components/common/Form'
import type { Collection } from '../../types/api'
import { UploadEntryRow } from './UploadEntryRow'
import { hasFinishedUpload, summarize, summaryText, uploadableIds } from './upload-selectors'
import type { useUploader } from './useUploader'
import s from './upload.module.css'

interface UploadQueueProps {
  uploader: ReturnType<typeof useUploader>
  autoIndex: boolean
  collections: Collection[]
  collectionId: string
  onCollectionChange: (id: string) => void
}

/** The selected-files card: target collection, row list, actions and summary. */
export function UploadQueue({
  uploader,
  autoIndex,
  collections,
  collectionId,
  onCollectionChange,
}: UploadQueueProps) {
  const { state, dispatch } = uploader
  const pending = uploadableIds(state).length
  const summary = summarize(state, autoIndex)
  const finished = hasFinishedUpload(state, autoIndex)
  const uploading = state.entries.some((entry) => entry.phase === 'uploading')

  return (
    <Card className={s.listCard}>
      <div className={s.controls}>
        <label className={s.collection}>
          <span>Add to collection (optional)</span>
          <select
            value={collectionId}
            onChange={(event) => onCollectionChange(event.target.value)}
            disabled={uploading}
          >
            <option value="">No collection</option>
            {collections.map((collection) => (
              <option key={collection.id} value={collection.id}>
                {collection.name}
              </option>
            ))}
          </select>
        </label>
        <div className={s.rowActions}>
          <Button
            variant="secondary"
            onClick={() => dispatch({ type: 'clear' })}
            disabled={uploading}
          >
            Clear list
          </Button>
          <Button
            onClick={() => void uploader.uploadAll()}
            disabled={pending === 0 || uploading}
            loading={uploading}
          >
            Upload &amp; Index{pending > 0 ? ` (${pending})` : ''}
          </Button>
        </div>
      </div>

      <ul className={s.list} aria-label="Selected files">
        {state.entries.map((entry) => (
          <UploadEntryRow
            key={entry.id}
            entry={entry}
            autoIndex={autoIndex}
            onRemove={() => dispatch({ type: 'remove', id: entry.id })}
            onSkip={() => dispatch({ type: 'skipDuplicate', id: entry.id })}
            onReplace={() => void uploader.replace(entry.id)}
            onRetry={() => uploader.retry(entry)}
          />
        ))}
      </ul>

      {uploader.pollError && (
        <p className={s.error} role="alert">
          Could not refresh indexing status: {uploader.pollError}
        </p>
      )}

      {(finished || summary.invalid > 0) && (
        <div className={s.summary}>
          <span aria-live="polite">{summaryText(summary)}</span>
          {finished && (
            <span className={s.rowActions}>
              <Button variant="secondary" onClick={() => dispatch({ type: 'clearFinished' })}>
                Clear finished
              </Button>
              <Link to="/files" className={s.linkButton}>
                View in My Files
              </Link>
            </span>
          )}
        </div>
      )}
    </Card>
  )
}
