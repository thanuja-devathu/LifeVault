import type { SearchMode } from '../../types/api'
import { MODE_OPTIONS } from './search-options'
import s from './search.module.css'

interface SearchModeSelectProps {
  mode: SearchMode | undefined
  rerankerEnabled: boolean
  /** Hint about the reranker is only shown once settings have loaded. */
  settingsLoaded: boolean
  onChange: (mode: SearchMode) => void
}

export function SearchModeSelect({
  mode,
  rerankerEnabled,
  settingsLoaded,
  onChange,
}: SearchModeSelectProps) {
  return (
    <div className={s.controls}>
      <label className={s.inlineField}>
        Search mode
        <select
          className={s.select}
          value={mode ?? ''}
          onChange={(event) => onChange(event.target.value as SearchMode)}
        >
          {mode === undefined && <option value="">Default</option>}
          {MODE_OPTIONS.map((modeOption) => (
            <option
              key={modeOption.value}
              value={modeOption.value}
              disabled={modeOption.value === 'hybrid_rerank' && !rerankerEnabled}
            >
              {modeOption.label}
            </option>
          ))}
        </select>
      </label>
      {!rerankerEnabled && settingsLoaded && (
        <span className={s.filterHint}>Enable the reranker in Settings → Indexing to use it.</span>
      )}
    </div>
  )
}
