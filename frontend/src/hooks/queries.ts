import { useQuery } from '@tanstack/react-query'
import { collectionsApi, dashboardApi, healthApi, settingsApi } from '../services/endpoints'
import type { DocumentListParams } from '../services/endpoints'

/** Single source of truth for React Query keys; nested keys extend their root so root invalidation cascades. */
export const queryKeys = {
  health: ['health'] as const,
  dependencies: ['dependencies'] as const,
  dashboard: ['dashboard'] as const,
  settings: ['settings'] as const,
  storage: ['settings', 'storage'] as const,
  about: ['settings', 'about'] as const,
  collections: ['collections'] as const,
  documents: ['documents'] as const,
  documentList: (params: DocumentListParams) => ['documents', 'list', params] as const,
  documentDetail: (id: string) => ['documents', 'detail', id] as const,
  documentContent: (id: string, ...variant: unknown[]) =>
    ['documents', 'content', id, ...variant] as const,
  documentMatches: (id: string, query: string) => ['documents', 'matches', id, query] as const,
  documentPicker: (query: string) => ['documents', 'picker', query] as const,
  search: ['search'] as const,
  searchResults: (...variant: unknown[]) => ['search', ...variant] as const,
  searchHistory: ['search-history'] as const,
  answer: (...variant: unknown[]) => ['answer', ...variant] as const,
  uploadStatus: (documentIds: string[], jobIds: string[]) =>
    ['upload-status', documentIds.join(','), jobIds.join(',')] as const,
  analytics: ['analytics'] as const,
  analyticsOverview: ['analytics', 'overview'] as const,
  analyticsDatasets: ['analytics', 'datasets'] as const,
  analyticsRuns: ['analytics', 'runs'] as const,
}

export function useSettings() {
  return useQuery({ queryKey: queryKeys.settings, queryFn: settingsApi.get, staleTime: 30_000 })
}

export function useCollections() {
  return useQuery({
    queryKey: queryKeys.collections,
    queryFn: async () => (await collectionsApi.list()).items,
  })
}

/** Polls faster while files are being indexed. */
export function useDashboardSummary() {
  return useQuery({
    queryKey: queryKeys.dashboard,
    queryFn: dashboardApi.summary,
    refetchInterval: (query) => ((query.state.data?.files_in_progress ?? 0) > 0 ? 2000 : 15_000),
  })
}

export function useDependencyHealth() {
  return useQuery({
    queryKey: queryKeys.dependencies,
    queryFn: healthApi.dependencies,
    staleTime: 10_000,
  })
}
