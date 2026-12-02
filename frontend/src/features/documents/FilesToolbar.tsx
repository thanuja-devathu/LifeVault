import { TextInput } from '../../components/common/Form'
import type { Collection } from '../../types/api'
import { SORTS, TYPE_FILTERS } from './files-options'
import type { SortOrder } from './files-options'
import s from './files.module.css'

interface FilesToolbarProps {
  search: string
  type: string
  sort: SortOrder
  collectionId: string
  collections: Collection[]
  onSearchChange: (value: string) => void
  onTypeChange: (value: string) => void
  onSortChange: (value: SortOrder) => void
  onCollectionChange: (value: string) => void
}

export function FilesToolbar({
  search,
  type,
  sort,
  collectionId,
  collections,
  onSearchChange,
  onTypeChange,
  onSortChange,
  onCollectionChange,
}: FilesToolbarProps) {
  return (
    <div className={s.toolbar} role="search" aria-label="Filter files">
      <TextInput
        type="search"
        className={s.search}
        placeholder="Search your files…"
        aria-label="Search files by name"
        value={search}
        onChange={(event) => onSearchChange(event.target.value)}
      />
      <select
        className={s.select}
        aria-label="File type"
        value={type}
        onChange={(event) => onTypeChange(event.target.value)}
      >
        {TYPE_FILTERS.map((typeFilter) => (
          <option key={typeFilter.value} value={typeFilter.value}>
            {typeFilter.label}
          </option>
        ))}
      </select>
      <select
        className={s.select}
        aria-label="Collection"
        value={collectionId}
        onChange={(event) => onCollectionChange(event.target.value)}
      >
        <option value="">All collections</option>
        {collections.map((collection) => (
          <option key={collection.id} value={collection.id}>
            {collection.name}
          </option>
        ))}
      </select>
      <select
        className={s.select}
        aria-label="Sort by"
        value={sort}
        onChange={(event) => onSortChange(event.target.value as SortOrder)}
      >
        {SORTS.map((sortChoice) => (
          <option key={sortChoice.value} value={sortChoice.value}>
            {sortChoice.label}
          </option>
        ))}
      </select>
    </div>
  )
}
