import { api } from '../api-client'
import type {
  AboutInfo,
  AnalyticsOverview,
  AnswerRequest,
  AnswerResponse,
  AppSettings,
  Collection,
  DashboardSummary,
  DependencyHealth,
  DocumentContent,
  DocumentMatch,
  DocumentOut,
  EvalDataset,
  EvalDatasetInput,
  EvalRun,
  HealthOut,
  HistoryItem,
  JobOut,
  Page,
  SearchMode,
  SearchRequest,
  SearchResponse,
  SettingsPatch,
  SettingsPatchResponse,
  StorageInfo,
  UploadItem,
} from '../../types/api'

export interface DocumentListParams {
  q?: string
  types?: string[]
  collection_id?: string
  status?: string
  ids?: string[]
  sort?: 'newest' | 'oldest' | 'name' | 'size'
  page?: number
  page_size?: number
}

export const healthApi = {
  health: () => api.get<HealthOut>('/health'),
  dependencies: () => api.get<DependencyHealth>('/health/dependencies'),
}

export const dashboardApi = {
  summary: () => api.get<DashboardSummary>('/dashboard/summary'),
}

export const documentsApi = {
  list: (documentListParams: DocumentListParams = {}) =>
    api.get<Page<DocumentOut>>('/documents', {
      q: documentListParams.q,
      types: documentListParams.types?.join(','),
      collection_id: documentListParams.collection_id,
      status: documentListParams.status,
      ids: documentListParams.ids?.join(','),
      sort: documentListParams.sort,
      page: documentListParams.page,
      page_size: documentListParams.page_size,
    }),
  get: (id: string) => api.get<DocumentOut>(`/documents/${id}`),
  content: (
    id: string,
    query: { sheet?: string; offset?: number; limit?: number; row?: number } = {},
  ) => api.get<DocumentContent>(`/documents/${id}/content`, query),
  matches: (id: string, query: string) =>
    api.get<{ items: DocumentMatch[] }>(`/documents/${id}/matches`, { q: query }),
  upload: (
    files: File[],
    opts: { duplicate_policy?: 'skip' | 'replace'; collection_id?: string },
  ) => {
    const form = new FormData()
    for (const file of files) form.append('files', file, file.name)
    return api.upload<{ items: UploadItem[] }>('/documents', form, opts)
  },
  remove: (id: string) => api.delete(`/documents/${id}`),
  rename: (id: string, displayName: string) =>
    api.patch<DocumentOut>(`/documents/${id}`, { display_name: displayName }),
  bulkDelete: (ids: string[]) => api.post<{ deleted: number }>('/documents/bulk-delete', { ids }),
  reindex: (id: string) => api.post<DocumentOut>(`/documents/${id}/reindex`),
  rebuildIndex: () => api.post<{ queued: number }>('/index/rebuild'),
}

export const jobsApi = {
  list: (ids?: string[], limit = 20) =>
    api.get<{ items: JobOut[] }>('/jobs', { ids: ids?.join(','), limit }),
  get: (id: string) => api.get<JobOut>(`/jobs/${id}`),
}

export const searchApi = {
  search: (body: SearchRequest) => api.post<SearchResponse>('/search', body),
  history: (limit = 10) => api.get<{ items: HistoryItem[] }>('/search/history', { limit }),
  clearHistory: () => api.delete('/search/history'),
  answer: (body: AnswerRequest) => api.post<AnswerResponse>('/answers', body),
}

export const collectionsApi = {
  list: () => api.get<{ items: Collection[] }>('/collections'),
  create: (body: { name: string; description?: string | null }) =>
    api.post<Collection>('/collections', body),
  update: (id: string, body: { name?: string; description?: string | null }) =>
    api.patch<Collection>(`/collections/${id}`, body),
  remove: (id: string) => api.delete(`/collections/${id}`),
  addDocuments: (id: string, document_ids: string[]) =>
    api.post<Collection>(`/collections/${id}/documents`, { document_ids }),
  removeDocument: (id: string, documentId: string) =>
    api.delete(`/collections/${id}/documents/${documentId}`),
}

export const analyticsApi = {
  overview: () => api.get<AnalyticsOverview>('/analytics/overview'),
}

export const evaluationApi = {
  datasets: () => api.get<{ items: EvalDataset[] }>('/evaluations/datasets'),
  dataset: (id: string) => api.get<EvalDataset>(`/evaluations/datasets/${id}`),
  createDataset: (body: EvalDatasetInput) => api.post<EvalDataset>('/evaluations/datasets', body),
  updateDataset: (id: string, body: EvalDatasetInput) =>
    api.put<EvalDataset>(`/evaluations/datasets/${id}`, body),
  deleteDataset: (id: string) => api.delete(`/evaluations/datasets/${id}`),
  runs: (limit = 20) => api.get<{ items: EvalRun[] }>('/evaluations/runs', { limit }),
  run: (id: string) => api.get<EvalRun>(`/evaluations/runs/${id}`),
  createRun: (body: { dataset_id: string; k?: number; methods?: SearchMode[] }) =>
    api.post<EvalRun>('/evaluations/runs', body),
}

export const settingsApi = {
  get: () => api.get<AppSettings>('/settings'),
  patch: (body: SettingsPatch) => api.patch<SettingsPatchResponse>('/settings', body),
  storage: () => api.get<StorageInfo>('/settings/storage'),
  about: () => api.get<AboutInfo>('/settings/about'),
  backup: () => api.download('/settings/backup'),
}
