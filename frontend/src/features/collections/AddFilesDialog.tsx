import { useInfiniteQuery, useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Button } from '../../components/common/Button'
import { Dialog } from '../../components/common/Dialog'
import { FileTypeIcon } from '../../components/common/FileBadges'
import { Field, TextInput } from '../../components/common/Form'
import { ErrorState, Spinner, errorMessage } from '../../components/feedback/feedback'
import { useToast } from '../../components/feedback/toast'
import { COLLECTION_DATA_KEYS, useInvalidate } from '../../hooks/invalidation'
import { queryKeys } from '../../hooks/queries'
import { useDebounced } from '../../hooks/useDebounced'
import { useSelection } from '../../hooks/useSelection'
import { collectionsApi, documentsApi } from '../../services/endpoints'
import type { Collection } from '../../types/api'
import { formatBytes, pluralize } from '../../utils/format'
import s from './collections.module.css'

const PAGE_SIZE = 50

interface AddFilesDialogProps {
  collection: Collection
  onClose: () => void
}

export function AddFilesDialog({ collection, onClose }: AddFilesDialogProps) {
  const refresh = useInvalidate(COLLECTION_DATA_KEYS)
  const toast = useToast()
  const [search, setSearch] = useState('')
  const debounced = useDebounced(search.trim(), 250)
  const { selected, isSelected, toggle } = useSelection<string>()

  const docs = useInfiniteQuery({
    queryKey: queryKeys.documentPicker(debounced),
    initialPageParam: 1,
    queryFn: ({ pageParam }) =>
      documentsApi.list({
        q: debounced || undefined,
        sort: 'name',
        page: pageParam,
        page_size: PAGE_SIZE,
      }),
    getNextPageParam: (last) =>
      last.page * last.page_size < last.total ? last.page + 1 : undefined,
  })

  const mutation = useMutation({
    mutationFn: () => collectionsApi.addDocuments(collection.id, [...selected]),
    onSuccess: async () => {
      await refresh()
      toast.success(`Added ${pluralize(selected.size, 'file')} to “${collection.name}”`)
      onClose()
    },
    onError: (error) => toast.error(errorMessage(error)),
  })

  const items = docs.data?.pages.flatMap((page) => page.items) ?? []
  const total = docs.data?.pages[0]?.total ?? 0

  return (
    <Dialog
      title={`Add files to ${collection.name}`}
      onClose={onClose}
      wide
      actions={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            onClick={() => mutation.mutate()}
            disabled={selected.size === 0}
            loading={mutation.isPending}
          >
            {selected.size > 0 ? `Add ${pluralize(selected.size, 'file')}` : 'Add files'}
          </Button>
        </>
      }
    >
      <Field label="Search files">
        {(id) => (
          <TextInput
            id={id}
            type="search"
            placeholder="Filter by file name…"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        )}
      </Field>
      {docs.isPending ? (
        <Spinner />
      ) : docs.isError ? (
        <ErrorState
          error={docs.error}
          title="Could not load files"
          onRetry={() => docs.refetch()}
        />
      ) : items.length === 0 ? (
        <p className="muted">
          {debounced ? 'No files match your search.' : 'You have not uploaded any files yet.'}
        </p>
      ) : (
        <>
          <ul className={s.pickList} aria-label="Files">
            {items.map((doc) => {
              const already = doc.collections.some(
                (collectionRef) => collectionRef.id === collection.id,
              )
              return (
                <li key={doc.id} className={s.pickItem}>
                  <label>
                    <input
                      type="checkbox"
                      checked={already || isSelected(doc.id)}
                      disabled={already}
                      onChange={() => toggle(doc.id)}
                    />
                    <FileTypeIcon extension={doc.extension} />
                    <span className={s.pickName}>{doc.original_filename}</span>
                  </label>
                  <span className={s.pickMeta}>
                    {already ? 'Already in collection' : formatBytes(doc.file_size_bytes)}
                  </span>
                </li>
              )
            })}
          </ul>
          <div className={s.pickFooter}>
            <span>
              Showing {items.length} of {total}
            </span>
            {docs.hasNextPage && (
              <Button
                variant="secondary"
                size="sm"
                loading={docs.isFetchingNextPage}
                onClick={() => docs.fetchNextPage()}
              >
                Load more
              </Button>
            )}
          </div>
        </>
      )}
    </Dialog>
  )
}
