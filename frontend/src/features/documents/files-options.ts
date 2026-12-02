import type { DocumentListParams } from '../../services/endpoints'

export const PAGE_SIZE = 20

export type SortOrder = NonNullable<DocumentListParams['sort']>

export interface TypeFilter {
  label: string
  value: string
  types: string[]
}

export const TYPE_FILTERS: TypeFilter[] = [
  { label: 'All types', value: '', types: [] },
  { label: 'PDF', value: 'pdf', types: ['pdf'] },
  { label: 'PNG', value: 'png', types: ['png'] },
  { label: 'JPG', value: 'jpg', types: ['jpg', 'jpeg'] },
  { label: 'DOCX', value: 'docx', types: ['docx'] },
  { label: 'TXT', value: 'txt', types: ['txt'] },
  { label: 'CSV', value: 'csv', types: ['csv'] },
  { label: 'XLSX', value: 'xlsx', types: ['xlsx'] },
]

export const SORTS: { label: string; value: SortOrder }[] = [
  { label: 'Newest first', value: 'newest' },
  { label: 'Oldest first', value: 'oldest' },
  { label: 'Name (A–Z)', value: 'name' },
  { label: 'Size (largest)', value: 'size' },
]
