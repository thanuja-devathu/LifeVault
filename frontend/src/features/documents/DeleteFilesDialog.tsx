import { ConfirmDialog } from '../../components/common/Dialog'
import type { DocumentOut } from '../../types/api'
import { pluralize } from '../../utils/format'

interface DeleteFilesDialogProps {
  docs: DocumentOut[]
  busy: boolean
  onConfirm: () => void
  onCancel: () => void
}

export function DeleteFilesDialog({ docs, busy, onConfirm, onCancel }: DeleteFilesDialogProps) {
  const single = docs.length === 1
  return (
    <ConfirmDialog
      title={single ? 'Delete this file?' : `Delete ${pluralize(docs.length, 'file')}?`}
      message={
        single ? (
          <>
            <strong>{docs[0]?.original_filename}</strong> will be permanently removed, including its
            search index entries and collection links. This cannot be undone.
          </>
        ) : (
          <>
            These {docs.length} files will be permanently removed, including their search index
            entries and collection links. This cannot be undone.
          </>
        )
      }
      confirmLabel="Delete"
      danger
      busy={busy}
      onConfirm={onConfirm}
      onCancel={onCancel}
    />
  )
}
