import { Card } from '../../components/common/Form'
import { ErrorState, SkeletonRows } from '../../components/feedback/feedback'
import { useSettings } from '../../hooks/queries'
import type { AppSettings, SearchMode } from '../../types/api'
import { SelectRow, ToggleRow } from './controls'
import s from './settings.module.css'
import { usePatchSettings } from './use-patch-settings'

type General = AppSettings['general']

const RESULT_COUNTS = [5, 10, 20, 30, 50]

export function GeneralSection() {
  const settings = useSettings()
  const patch = usePatchSettings({ optimistic: true })

  if (settings.isPending) return <SkeletonRows rows={4} height={48} />
  if (settings.isError) {
    return (
      <ErrorState
        error={settings.error}
        title="Could not load settings"
        onRetry={() => settings.refetch()}
      />
    )
  }
  const generalSettings = settings.data.general
  const save = (change: Partial<General>) => patch.mutate({ general: change })
  const rerankerOn = settings.data.indexing.reranker_enabled
  const limitOptions = RESULT_COUNTS.includes(generalSettings.default_result_limit)
    ? RESULT_COUNTS
    : [...RESULT_COUNTS, generalSettings.default_result_limit].sort((left, right) => left - right)

  return (
    <Card className={s.panel}>
      <h2 className={s.panelTitle}>General</h2>
      <ToggleRow
        label="Auto-index new files"
        description="Automatically process and index files after upload."
        checked={generalSettings.auto_index}
        onChange={(auto_index) => save({ auto_index })}
      />
      <ToggleRow
        label="Show file preview in results"
        checked={generalSettings.show_preview}
        onChange={(show_preview) => save({ show_preview })}
      />
      <ToggleRow
        label="Keep search history"
        description="Turn off to stop recording searches on this device."
        checked={generalSettings.keep_search_history}
        onChange={(keep_search_history) => save({ keep_search_history })}
      />
      <SelectRow
        label="Default search mode"
        value={generalSettings.default_search_mode}
        options={[
          { value: 'keyword', label: 'Keyword' },
          { value: 'semantic', label: 'Semantic' },
          { value: 'hybrid', label: 'Hybrid' },
          {
            value: 'hybrid_rerank',
            label: 'Hybrid + Reranker',
            disabled: !rerankerOn && generalSettings.default_search_mode !== 'hybrid_rerank',
          },
        ]}
        onChange={(value) => save({ default_search_mode: value as SearchMode })}
      />
      <SelectRow
        label="Default result count"
        value={String(generalSettings.default_result_limit)}
        options={limitOptions.map((resultCount) => ({
          value: String(resultCount),
          label: `${resultCount} results`,
        }))}
        onChange={(value) => save({ default_result_limit: Number(value) })}
      />
      <SelectRow
        label="Theme"
        value={generalSettings.theme}
        options={[
          { value: 'light', label: 'Light' },
          { value: 'dark', label: 'Dark' },
          { value: 'system', label: 'System' },
        ]}
        onChange={(value) => save({ theme: value as General['theme'] })}
      />
      <SelectRow
        label="Startup page"
        value={generalSettings.startup_page}
        options={[
          { value: 'home', label: 'Home' },
          { value: 'search', label: 'Search' },
          { value: 'files', label: 'My Files' },
        ]}
        onChange={(value) => save({ startup_page: value as General['startup_page'] })}
      />
    </Card>
  )
}
