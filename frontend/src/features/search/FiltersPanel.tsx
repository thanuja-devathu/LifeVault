import type { Collection } from '../../types/api'
import { fileTypeLabel } from '../../utils/format'
import type { DateRange, SearchState } from '../../utils/search-state'
import s from './search.module.css'

const RANGES: { value: DateRange; label: string }[] = [
  { value: 'any', label: 'Any time' },
  { value: '7d', label: 'Last 7 days' },
  { value: '30d', label: 'Last 30 days' },
  { value: '6m', label: 'Last 6 months' },
]

interface FiltersPanelProps {
  state: SearchState
  /** Counts per file type; includes types seen earlier for this query so selections stay visible. */
  fileTypes: Record<string, number>
  collections: Collection[]
  onChange: (patch: Partial<SearchState>) => void
}

export function FiltersPanel({ state, fileTypes, collections, onChange }: FiltersPanelProps) {
  const typeNames = [...new Set([...Object.keys(fileTypes), ...state.types])].sort()

  const toggleType = (type: string) => {
    const types = state.types.includes(type)
      ? state.types.filter((selectedType) => selectedType !== type)
      : [...state.types, type]
    onChange({ types })
  }

  return (
    <aside className={s.filters} aria-label="Search filters">
      <h2>Filters</h2>

      <fieldset className={s.group}>
        <legend>File type</legend>
        {typeNames.length === 0 && <p className={s.filterHint}>Types appear after a search.</p>}
        {typeNames.map((type) => (
          <label key={type} className={s.option}>
            <input
              type="checkbox"
              checked={state.types.includes(type)}
              onChange={() => toggleType(type)}
            />
            <span>{fileTypeLabel(type)}</span>
            <span className={s.count}>({fileTypes[type] ?? 0})</span>
          </label>
        ))}
      </fieldset>

      <fieldset className={s.group}>
        <legend>Date modified</legend>
        {RANGES.map((range) => (
          <label key={range.value} className={s.option}>
            <input
              type="radio"
              name="date-range"
              checked={state.range === range.value}
              onChange={() => onChange({ range: range.value })}
            />
            <span>{range.label}</span>
          </label>
        ))}
      </fieldset>

      <div className={s.group}>
        <label htmlFor="filter-collection" style={{ fontWeight: 650, display: 'block' }}>
          Collection
        </label>
        <select
          id="filter-collection"
          className={s.select}
          style={{ marginTop: 8, width: '100%' }}
          value={state.collection ?? ''}
          onChange={(event) => onChange({ collection: event.target.value || null })}
        >
          <option value="">All collections</option>
          {collections.map((collection) => (
            <option key={collection.id} value={collection.id}>
              {collection.name}
            </option>
          ))}
        </select>
      </div>
    </aside>
  )
}
