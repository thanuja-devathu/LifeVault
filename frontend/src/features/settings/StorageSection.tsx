import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Button } from '../../components/common/Button'
import { Card, Field, TextInput } from '../../components/common/Form'
import { ErrorState, SkeletonRows } from '../../components/feedback/feedback'
import { queryKeys, useSettings } from '../../hooks/queries'
import { settingsApi } from '../../services/endpoints'
import type { StorageInfo } from '../../types/api'
import { formatBytes, formatStoragePath } from '../../utils/format'
import { BackupCard } from './BackupCard'
import s from './settings.module.css'
import { SelectRow } from './controls'
import { usePatchSettings } from './use-patch-settings'

function UsageBar({ label, bytes, total }: { label: string; bytes: number; total: number }) {
  const pct = total > 0 ? Math.min(100, (bytes / total) * 100) : 0
  return (
    <div>
      <div className={s.barHead}>
        <span>{label}</span>
        <span>{formatBytes(bytes)}</span>
      </div>
      <div
        className={s.track}
        role="progressbar"
        aria-label={`${label} usage`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(pct)}
        aria-valuetext={`${formatBytes(bytes)} (${pct.toFixed(1)}% of total)`}
      >
        <div className={s.fill} style={{ width: `${pct}%` }} />
      </div>
    </div>
  )
}

function BudgetForm({ currentMb }: { currentMb: number }) {
  const [mode, setMode] = useState(
    currentMb === -1 ? 'system' : currentMb === 0 ? 'none' : 'custom',
  )
  const [value, setValue] = useState(String(currentMb > 0 ? currentMb : 2048))
  const [error, setError] = useState<string | null>(null)
  const patch = usePatchSettings({ successMessage: 'Storage budget saved' })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const mb = mode === 'system' ? -1 : mode === 'none' ? 0 : Number(value)
    if (mode === 'custom' && (!/^\d+$/.test(value.trim()) || mb < 1 || mb > 10_000_000)) {
      setError('Enter a whole number of megabytes between 1 and 10000000.')
      return
    }
    setError(null)
    patch.mutate({ storage: { storage_budget_mb: mb } })
  }

  return (
    <form onSubmit={submit} noValidate className={s.stack}>
      <SelectRow
        label="Storage budget mode"
        value={mode}
        options={[
          { value: 'system', label: 'System available space' },
          { value: 'custom', label: 'Custom budget' },
          { value: 'none', label: 'No budget' },
        ]}
        onChange={(nextMode) => {
          setMode(nextMode)
          setError(null)
        }}
      />
      {mode === 'system' && (
        <p>
          Uses the free space on the drive containing LifeVault's data. This space is shared with
          other applications, not reserved. The budget updates as disk space changes.
        </p>
      )}
      {mode === 'custom' && (
        <Field label="Storage budget (MB)" error={error}>
          {(id) => (
            <TextInput
              id={id}
              type="number"
              min={1}
              max={10_000_000}
              value={value}
              onChange={(event) => setValue(event.target.value)}
              aria-invalid={error ? true : undefined}
            />
          )}
        </Field>
      )}
      <Button
        type="submit"
        loading={patch.isPending}
        disabled={(mode === 'system' ? -1 : mode === 'none' ? 0 : Number(value)) === currentMb}
      >
        Save budget
      </Button>
    </form>
  )
}

function StorageView({ info: storageInfo, budgetMb }: { info: StorageInfo; budgetMb: number }) {
  const categories = [
    { label: 'Uploads', bytes: storageInfo.uploads_bytes },
    { label: 'Database', bytes: storageInfo.database_bytes },
    { label: 'Search index', bytes: storageInfo.index_bytes },
    { label: 'Models', bytes: storageInfo.models_bytes },
    { label: 'Logs', bytes: storageInfo.logs_bytes },
  ]
  const budgetBytes = storageInfo.storage_budget_bytes
  const overBudget = budgetBytes !== null && storageInfo.total_bytes > budgetBytes

  return (
    <div className={s.stack}>
      <Card className={s.panel}>
        <h2 className={s.panelTitle}>Storage</h2>
        <dl className={s.kv}>
          <div>
            <dt>Data directory</dt>
            <dd className={s.mono}>{formatStoragePath(storageInfo.data_dir)}</dd>
          </div>
          <div>
            <dt>Total used</dt>
            <dd>{formatBytes(storageInfo.total_bytes)}</dd>
          </div>
          <div>
            <dt>Disk free</dt>
            <dd>{formatBytes(storageInfo.disk_free_bytes)}</dd>
          </div>
        </dl>
        <h3 className={s.subTitle}>Usage by category</h3>
        <div className={s.bars}>
          {categories.map((category) => (
            <UsageBar
              key={category.label}
              label={category.label}
              bytes={category.bytes}
              total={storageInfo.total_bytes}
            />
          ))}
        </div>
        <h3 className={s.subTitle}>Budget</h3>
        <p>Budgets are informational and do not reserve space or block uploads.</p>
        {budgetBytes !== null && (
          <div className={s.bars}>
            <div>
              <div className={s.barHead}>
                <span>
                  {formatBytes(storageInfo.total_bytes)} of {formatBytes(budgetBytes)} budget
                </span>
                {overBudget && <span style={{ color: 'var(--color-danger)' }}>Over budget</span>}
              </div>
              <div
                className={s.track}
                role="progressbar"
                aria-label="Storage budget used"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.min(
                  100,
                  Math.round((storageInfo.total_bytes / budgetBytes) * 100),
                )}
              >
                <div
                  className={`${s.fill} ${overBudget ? s.fillWarn : ''}`}
                  style={{
                    width: `${Math.min(100, (storageInfo.total_bytes / budgetBytes) * 100)}%`,
                  }}
                />
              </div>
            </div>
          </div>
        )}
        <BudgetForm key={budgetMb} currentMb={budgetMb} />
      </Card>

      <Card className={s.panel}>
        <h2 className={s.panelTitle}>Logs</h2>
        <dl className={s.kv}>
          <div>
            <dt>Log directory</dt>
            <dd className={s.mono}>{formatStoragePath(storageInfo.log_dir)}</dd>
          </div>
          <div>
            <dt>Log file</dt>
            <dd className={s.mono}>{storageInfo.log_file}</dd>
          </div>
          <div>
            <dt>Level</dt>
            <dd>{storageInfo.log_level}</dd>
          </div>
          <div>
            <dt>Max file size</dt>
            <dd>{formatBytes(storageInfo.log_max_bytes)}</dd>
          </div>
          <div>
            <dt>Rotated files kept</dt>
            <dd>{storageInfo.log_backup_count}</dd>
          </div>
        </dl>
      </Card>

      <BackupCard />
    </div>
  )
}

export function StorageSection() {
  const storage = useQuery({
    queryKey: queryKeys.storage,
    queryFn: settingsApi.storage,
    refetchInterval: 15_000,
  })
  const settings = useSettings()

  if (storage.isPending || settings.isPending) return <SkeletonRows rows={5} height={48} />
  if (storage.isError || settings.isError) {
    return (
      <ErrorState
        error={storage.error ?? settings.error}
        title="Could not load storage information"
        onRetry={() => {
          void storage.refetch()
          void settings.refetch()
        }}
      />
    )
  }
  return <StorageView info={storage.data} budgetMb={settings.data.storage.storage_budget_mb} />
}
