import { useMutation, useQueryClient } from '@tanstack/react-query'
import { errorMessage } from '../../components/feedback/feedback'
import { useToast } from '../../components/feedback/toast'
import { queryKeys } from '../../hooks/queries'
import { settingsApi } from '../../services/endpoints'
import type { AppSettings, SettingsPatch, SettingsPatchResponse } from '../../types/api'

function merge(current: AppSettings, patch: SettingsPatch): AppSettings {
  return {
    general: { ...current.general, ...patch.general },
    indexing: { ...current.indexing, ...patch.indexing },
    storage: { ...current.storage, ...patch.storage },
  }
}

/** PATCH /settings with an optimistic cache update that is rolled back on failure. */
export function usePatchSettings(options: { optimistic?: boolean; successMessage?: string } = {}) {
  const { optimistic = false, successMessage = 'Settings saved' } = options
  const queryClient = useQueryClient()
  const toast = useToast()

  return useMutation<
    SettingsPatchResponse,
    unknown,
    SettingsPatch,
    { previous: AppSettings | undefined }
  >({
    mutationFn: (patch) => settingsApi.patch(patch),
    onMutate: async (patch) => {
      await queryClient.cancelQueries({ queryKey: queryKeys.settings })
      const previous = queryClient.getQueryData<AppSettings>(queryKeys.settings)
      if (optimistic && previous) {
        queryClient.setQueryData<AppSettings>(queryKeys.settings, merge(previous, patch))
      }
      return { previous }
    },
    onError: (error, _patch, context) => {
      if (context?.previous) queryClient.setQueryData(queryKeys.settings, context.previous)
      toast.error(errorMessage(error))
    },
    onSuccess: (response) => {
      queryClient.setQueryData(queryKeys.settings, response.settings)
      toast.success(successMessage)
    },
    onSettled: async (_response, _error, patch) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.settings }),
        ...(patch.storage
          ? [queryClient.invalidateQueries({ queryKey: queryKeys.dashboard })]
          : []),
      ])
    },
  })
}
