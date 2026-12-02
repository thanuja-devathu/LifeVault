import { Button } from '../../components/common/Button'
import { Dialog } from '../../components/common/Dialog'

interface ReindexRequiredDialogProps {
  busy: boolean
  onCancel: () => void
  onSaveOnly: () => void
  onSaveAndReindex: () => void
}

export function ReindexRequiredDialog({
  busy,
  onCancel,
  onSaveOnly,
  onSaveAndReindex,
}: ReindexRequiredDialogProps) {
  return (
    <Dialog
      title="Re-index required"
      onClose={onCancel}
      actions={
        <>
          <Button variant="secondary" onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
          <Button variant="secondary" onClick={onSaveOnly} disabled={busy}>
            Save only
          </Button>
          <Button onClick={onSaveAndReindex} loading={busy}>
            Save &amp; re-index all
          </Button>
        </>
      }
    >
      <p>
        You changed the embedding model or the chunking settings. Embeddings and chunks are specific
        to the model and chunk size that produced them, so{' '}
        <strong>all files must be re-indexed</strong> before search results are reliable again.
      </p>
      <p className="muted">
        “Save only” keeps your existing index until you rebuild it manually; results may be
        inconsistent until then.
      </p>
    </Dialog>
  )
}
