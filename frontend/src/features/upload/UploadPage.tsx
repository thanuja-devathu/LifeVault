import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Notice } from '../../components/feedback/feedback'
import { useCollections, useSettings } from '../../hooks/queries'
import { Dropzone } from './Dropzone'
import { UploadQueue } from './UploadQueue'
import { useUploader } from './useUploader'
import s from './upload.module.css'

const DEFAULT_MAX_MB = 50

export function UploadPage({ pollIntervalMs = 1500 }: { pollIntervalMs?: number }) {
  const settings = useSettings()
  const collections = useCollections()
  const [collectionId, setCollectionId] = useState('')

  const maxMb = settings.data?.indexing.max_upload_mb ?? DEFAULT_MAX_MB
  const autoIndex = settings.data?.general.auto_index ?? true
  const uploader = useUploader({ maxMb, autoIndex, collectionId, pollIntervalMs })

  return (
    <div className={s.page}>
      <div className={s.header}>
        <Link to="/files" className={s.back} aria-label="Back to My Files">
          ←
        </Link>
        <h1>Upload &amp; Index Files</h1>
      </div>

      <Dropzone maxMb={maxMb} onFiles={uploader.addFiles} />

      {!autoIndex && (
        <Notice>
          Auto-index is turned off. Uploaded files stay in “queued” until you re-index them from My
          Files.
        </Notice>
      )}

      {uploader.state.entries.length > 0 && (
        <UploadQueue
          uploader={uploader}
          autoIndex={autoIndex}
          collections={collections.data ?? []}
          collectionId={collectionId}
          onCollectionChange={setCollectionId}
        />
      )}
    </div>
  )
}
