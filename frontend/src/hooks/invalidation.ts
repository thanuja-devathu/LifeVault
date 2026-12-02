import { useQueryClient } from '@tanstack/react-query'
import type { QueryKey } from '@tanstack/react-query'
import { useCallback } from 'react'
import { queryKeys } from './queries'

/** Everything that can show a file's name, status, size or collections. */
export const FILE_DATA_KEYS: readonly QueryKey[] = [
  queryKeys.documents,
  queryKeys.dashboard,
  queryKeys.collections,
  queryKeys.search,
]

/** Collection membership changed: collection counts and per-file collection badges. */
export const COLLECTION_DATA_KEYS: readonly QueryKey[] = [
  queryKeys.collections,
  queryKeys.documents,
]

/** Datasets, runs and the overview are derived from each other. */
export const ANALYTICS_DATA_KEYS: readonly QueryKey[] = [queryKeys.analytics]

export const SETTINGS_DATA_KEYS: readonly QueryKey[] = [queryKeys.settings]

/** Returns a stable callback that invalidates every given query root. */
export function useInvalidate(keys: readonly QueryKey[]): () => Promise<void> {
  const queryClient = useQueryClient()
  return useCallback(async () => {
    await Promise.all(keys.map((queryKey) => queryClient.invalidateQueries({ queryKey })))
  }, [queryClient, keys])
}
