import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Button } from '../../components/common/Button'
import { Dialog } from '../../components/common/Dialog'
import {
  EmptyState,
  ErrorState,
  SkeletonRows,
  errorMessage,
} from '../../components/feedback/feedback'
import { useToast } from '../../components/feedback/toast'
import { FILE_DATA_KEYS, useInvalidate } from '../../hooks/invalidation'
import { useCollections } from '../../hooks/queries'
import { collectionsApi } from '../../services/endpoints'
import { pluralize } from '../../utils/format'
import s from './files.module.css'

interface Props {
  documentIds: string[]
  onClose: () => void
  onMoved?: () => void
}

export function MoveToCollectionDialog({ documentIds, onClose, onMoved }: Props) {
  const collections = useCollections()
  const refresh = useInvalidate(FILE_DATA_KEYS)
  const toast = useToast()
  const [selected, setSelected] = useState('')

  const move = useMutation({
    mutationFn: (collectionId: string) => collectionsApi.addDocuments(collectionId, documentIds),
    onSuccess: (collection) => {
      toast.success(`Added ${pluralize(documentIds.length, 'file')} to “${collection.name}”`)
      onMoved?.()
      onClose()
    },
    onError: (error) => toast.error(`Could not add to collection: ${errorMessage(error)}`),
    onSettled: () => void refresh(),
  })

  const items = collections.data ?? []
  return (
    <Dialog
      title="Move to collection"
      onClose={onClose}
      actions={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            disabled={!selected}
            loading={move.isPending}
            onClick={() => move.mutate(selected)}
          >
            Add to collection
          </Button>
        </>
      }
    >
      {collections.isPending ? (
        <SkeletonRows rows={3} height={36} />
      ) : collections.isError ? (
        <ErrorState
          error={collections.error}
          title="Could not load collections"
          onRetry={() => void collections.refetch()}
        />
      ) : items.length === 0 ? (
        <EmptyState title="No collections yet">
          Create a collection first on the Collections page.
        </EmptyState>
      ) : (
        <fieldset className={s.radioList}>
          <legend className="sr-only">Collection</legend>
          {items.map((collection) => (
            <label key={collection.id} className={s.radioRow}>
              <input
                type="radio"
                name="collection"
                value={collection.id}
                checked={selected === collection.id}
                onChange={() => setSelected(collection.id)}
              />
              <span>{collection.name}</span>
              <span className="muted">{pluralize(collection.file_count, 'file')}</span>
            </label>
          ))}
        </fieldset>
      )}
    </Dialog>
  )
}
