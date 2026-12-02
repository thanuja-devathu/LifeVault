import { useMutation, useQueryClient } from '@tanstack/react-query'
import { errorMessage } from '../../components/feedback/feedback'
import { useToast } from '../../components/feedback/toast'
import { FILE_DATA_KEYS, SETTINGS_DATA_KEYS, useInvalidate } from '../../hooks/invalidation'
import { queryKeys } from '../../hooks/queries'
import { documentsApi, settingsApi } from '../../services/endpoints'
import type { SettingsPatchResponse } from '../../types/api'
import { pluralize } from '../../utils/format'
import type { IndexingSettings } from './indexing-validation'

interface SaveIndexingVariables {
  changes: Partial<IndexingSettings>
  /** Also queue every file for re-indexing once the settings are saved. */
  reindex: boolean
}

interface SaveIndexingOptions {
  onSaved: (response: SettingsPatchResponse) => void
  onFailed: () => void
}

/** Saves indexing settings, optionally rebuilds the index, and reports the outcome by toast. */
export function useSaveIndexing({ onSaved, onFailed }: SaveIndexingOptions) {
  const queryClient = useQueryClient()
  const toast = useToast()
  const refreshSettings = useInvalidate(SETTINGS_DATA_KEYS)
  const refreshFiles = useInvalidate(FILE_DATA_KEYS)

  return useMutation({
    mutationFn: async ({ changes, reindex }: SaveIndexingVariables) => {
      const response = await settingsApi.patch({ indexing: changes })
      queryClient.setQueryData(queryKeys.settings, response.settings)
      await refreshSettings()
      let queued: number | null = null
      let reindexError: unknown = null
      if (reindex) {
        try {
          queued = (await documentsApi.rebuildIndex()).queued
        } catch (error) {
          reindexError = error
        }
      }
      return { response, queued, reindexError }
    },
    onSuccess: async ({ response, queued, reindexError }) => {
      onSaved(response)
      if (reindexError) {
        toast.error(`Settings saved, but re-indexing failed: ${errorMessage(reindexError)}`)
      } else if (queued !== null) {
        toast.success(`Settings saved. ${pluralize(queued, 'file')} queued for re-indexing.`)
        await refreshFiles()
      } else if (response.reindex_required) {
        toast.info('Settings saved. Re-index your files before relying on search results.')
      } else {
        toast.success('Indexing settings saved')
      }
    },
    onError: (error) => {
      onFailed()
      toast.error(errorMessage(error))
    },
  })
}
