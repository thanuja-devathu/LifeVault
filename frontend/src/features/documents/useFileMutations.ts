import { useMutation } from '@tanstack/react-query'
import { errorMessage } from '../../components/feedback/feedback'
import { useToast } from '../../components/feedback/toast'
import { FILE_DATA_KEYS, useInvalidate } from '../../hooks/invalidation'
import { documentsApi } from '../../services/endpoints'
import type { DocumentOut } from '../../types/api'
import { pluralize } from '../../utils/format'

type DocumentRef = Pick<DocumentOut, 'id' | 'original_filename'>

interface DeleteFilesOptions {
  onDeleted: (docs: DocumentOut[]) => void
  onFinished: () => void
}

export function useDeleteFiles({ onDeleted, onFinished }: DeleteFilesOptions) {
  const toast = useToast()
  const refresh = useInvalidate(FILE_DATA_KEYS)
  return useMutation({
    mutationFn: async (docs: DocumentOut[]) => {
      if (docs.length === 1 && docs[0]) {
        await documentsApi.remove(docs[0].id)
        return 1
      }
      return (await documentsApi.bulkDelete(docs.map((doc) => doc.id))).deleted
    },
    onSuccess: (count, docs) => {
      toast.success(
        count === 1 && docs[0]
          ? `Deleted ${docs[0].original_filename}`
          : `Deleted ${pluralize(count, 'file')}`,
      )
      onDeleted(docs)
      onFinished()
    },
    onError: (error) => {
      toast.error(`Delete failed: ${errorMessage(error)}`)
      onFinished()
    },
    onSettled: () => void refresh(),
  })
}

export function useReindexFile() {
  const toast = useToast()
  const refresh = useInvalidate(FILE_DATA_KEYS)
  return useMutation({
    mutationFn: (doc: DocumentRef) => documentsApi.reindex(doc.id),
    onSuccess: (_data, doc) => toast.success(`Re-indexing ${doc.original_filename}`),
    onError: (error, doc) =>
      toast.error(`Could not re-index ${doc.original_filename}: ${errorMessage(error)}`),
    onSettled: () => void refresh(),
  })
}

interface RenameVariables {
  doc: DocumentRef
  displayName: string
}

/** Errors are not toasted: the rename dialog shows the server's validation message inline. */
export function useRenameFile() {
  const toast = useToast()
  const refresh = useInvalidate(FILE_DATA_KEYS)
  return useMutation({
    mutationFn: ({ doc, displayName }: RenameVariables) => documentsApi.rename(doc.id, displayName),
    onSuccess: (renamed, { doc }) =>
      toast.success(`Renamed ${doc.original_filename} to ${renamed.original_filename}`),
    onSettled: () => void refresh(),
  })
}
