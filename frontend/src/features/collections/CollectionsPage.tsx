import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '../../components/common/Button'
import { Card } from '../../components/common/Form'
import { ConfirmDialog } from '../../components/common/Dialog'
import { Menu } from '../../components/common/Menu'
import { Icon } from '../../components/layout/Icon'
import {
  EmptyState,
  ErrorState,
  PageHeader,
  SkeletonRows,
  errorMessage,
} from '../../components/feedback/feedback'
import { useToast } from '../../components/feedback/toast'
import { COLLECTION_DATA_KEYS, useInvalidate } from '../../hooks/invalidation'
import { useCollections } from '../../hooks/queries'
import { collectionsApi } from '../../services/endpoints'
import type { Collection } from '../../types/api'
import { pluralize } from '../../utils/format'
import { AddFilesDialog } from './AddFilesDialog'
import { CollectionFormDialog } from './CollectionFormDialog'
import s from './collections.module.css'

/** Example names shown only as empty-state chips; selecting one prefills the create dialog. */
const COLLECTION_SUGGESTIONS = ['University', 'Travel', 'Work', 'Personal', 'Projects']

type DialogState =
  | { kind: 'create'; initialName: string }
  | { kind: 'edit'; collection: Collection }
  | { kind: 'add'; collection: Collection }
  | { kind: 'delete'; collection: Collection }
  | null

export function CollectionsPage() {
  const collections = useCollections()
  const refresh = useInvalidate(COLLECTION_DATA_KEYS)
  const toast = useToast()
  const [dialog, setDialog] = useState<DialogState>(null)

  const remove = useMutation({
    mutationFn: (id: string) => collectionsApi.remove(id),
    onSuccess: async (_data, id) => {
      await refresh()
      const name =
        collections.data?.find((collection) => collection.id === id)?.name ?? 'Collection'
      toast.success(`Deleted “${name}”. Its files were kept.`)
      setDialog(null)
    },
    onError: (error) => {
      toast.error(errorMessage(error))
      setDialog(null)
    },
  })

  const close = () => setDialog(null)
  const items = collections.data ?? []

  return (
    <div>
      <PageHeader
        title="Collections"
        subtitle="Group related files so you can browse and search them together."
        actions={
          <Button onClick={() => setDialog({ kind: 'create', initialName: '' })}>
            + New Collection
          </Button>
        }
      />

      {collections.isPending ? (
        <SkeletonRows rows={3} height={120} />
      ) : collections.isError ? (
        <ErrorState
          error={collections.error}
          title="Could not load collections"
          onRetry={() => collections.refetch()}
        />
      ) : items.length === 0 ? (
        <EmptyState
          title="No collections yet"
          action={
            <>
              <p className="muted">Start from a suggestion or create your own:</p>
              <div className={s.chips}>
                {COLLECTION_SUGGESTIONS.map((name) => (
                  <button
                    key={name}
                    type="button"
                    className={s.chip}
                    onClick={() => setDialog({ kind: 'create', initialName: name })}
                  >
                    {name}
                  </button>
                ))}
              </div>
            </>
          }
        >
          Collections are folders you define. Nothing is created until you confirm.
        </EmptyState>
      ) : (
        <ul className={s.grid} style={{ listStyle: 'none', padding: 0, margin: 0 }}>
          {items.map((collection) => (
            <li key={collection.id}>
              <Card className={s.cardItem}>
                <div className={s.cardTop}>
                  <span className={s.folder}>
                    <Icon name="files" />
                  </span>
                  <Menu
                    label={`Actions for ${collection.name}`}
                    items={[
                      {
                        label: 'Rename / Edit',
                        onSelect: () => setDialog({ kind: 'edit', collection: collection }),
                      },
                      {
                        label: 'Add files',
                        onSelect: () => setDialog({ kind: 'add', collection: collection }),
                      },
                      {
                        label: 'Delete',
                        danger: true,
                        onSelect: () => setDialog({ kind: 'delete', collection: collection }),
                      },
                    ]}
                  />
                </div>
                <h2 className={s.name} title={collection.name}>
                  {collection.name}
                </h2>
                <span className={s.count}>{pluralize(collection.file_count, 'file')}</span>
                {collection.description && (
                  <p className={s.description} title={collection.description}>
                    {collection.description}
                  </p>
                )}
                <Link
                  className={s.viewLink}
                  to={`/files?collection=${encodeURIComponent(collection.id)}`}
                  aria-label={`View files in ${collection.name}`}
                >
                  View files →
                </Link>
              </Card>
            </li>
          ))}
        </ul>
      )}

      {dialog?.kind === 'create' && (
        <CollectionFormDialog initialName={dialog.initialName} onClose={close} />
      )}
      {dialog?.kind === 'edit' && (
        <CollectionFormDialog collection={dialog.collection} onClose={close} />
      )}
      {dialog?.kind === 'add' && <AddFilesDialog collection={dialog.collection} onClose={close} />}
      {dialog?.kind === 'delete' && (
        <ConfirmDialog
          title="Delete collection"
          danger
          confirmLabel="Delete collection"
          busy={remove.isPending}
          message={
            <>
              Delete “{dialog.collection.name}”? Your files will <strong>not</strong> be deleted —
              they are only removed from this collection.
            </>
          }
          onConfirm={() => remove.mutate(dialog.collection.id)}
          onCancel={close}
        />
      )}
    </div>
  )
}
