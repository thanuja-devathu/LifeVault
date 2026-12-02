import { useMutation } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { Button } from '../../components/common/Button'
import { ConfirmDialog } from '../../components/common/Dialog'
import { Card, TextInput } from '../../components/common/Form'
import { EmptyState, errorMessage } from '../../components/feedback/feedback'
import { useToast } from '../../components/feedback/toast'
import { ANALYTICS_DATA_KEYS, useInvalidate } from '../../hooks/invalidation'
import { evaluationApi } from '../../services/endpoints'
import type { EvalDataset } from '../../types/api'
import { formatDate } from '../../utils/format'
import s from './analytics.module.css'
import { DatasetDetailsDialog } from './DatasetDetailsDialog'
import { serializeDataset } from './dataset-validation'

interface DatasetListProps {
  datasets: EvalDataset[]
  selectedId: string | undefined
  onSelect: (id: string) => void
  onCreate: () => void
}

async function downloadDataset(id: string) {
  const dataset = await evaluationApi.dataset(id)
  const filename = dataset.name
    .replace(/[^a-zA-Z0-9_-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 100)
  const url = URL.createObjectURL(
    new Blob([serializeDataset(dataset)], { type: 'application/json' }),
  )
  const link = document.createElement('a')
  link.href = url
  link.download = `${filename || 'evaluation-dataset'}.json`
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function DatasetList({ datasets, selectedId, onSelect, onCreate }: DatasetListProps) {
  const refresh = useInvalidate(ANALYTICS_DATA_KEYS)
  const toast = useToast()
  const [toDelete, setToDelete] = useState<EvalDataset | null>(null)
  const [detailId, setDetailId] = useState<string>()
  const [search, setSearch] = useState('')
  const titleId = useId()
  const term = search.trim().toLowerCase()
  const visibleDatasets = datasets.filter((dataset) => dataset.name.toLowerCase().includes(term))

  const download = useMutation({
    mutationFn: downloadDataset,
    onError: (error) => toast.error(`Could not download dataset: ${errorMessage(error)}`),
  })

  const remove = useMutation({
    mutationFn: (id: string) => evaluationApi.deleteDataset(id),
    onSuccess: async () => {
      await refresh()
      toast.success('Dataset deleted')
      setToDelete(null)
    },
    onError: (error) => {
      toast.error(errorMessage(error))
      setToDelete(null)
    },
  })

  return (
    <Card role="region" aria-labelledby={titleId}>
      <div className={s.datasetHeader}>
        <h2 id={titleId}>Datasets</h2>
        <span className={s.datasetMeta}>{datasets.length.toLocaleString()} total</span>
      </div>
      {datasets.length === 0 ? (
        <EmptyState
          title="No evaluation dataset yet"
          action={<Button onClick={onCreate}>Create your first dataset</Button>}
        >
          Write a few realistic queries and label which of your files should be found for each.
          Metrics appear here once you run an evaluation.
        </EmptyState>
      ) : (
        <TextInput
          className={s.datasetSearch}
          type="search"
          aria-label="Search datasets by name"
          placeholder="Search datasets…"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      )}
      {datasets.length > 0 && visibleDatasets.length === 0 && (
        <p className={s.datasetMeta} role="status">
          No datasets match your search.
        </p>
      )}
      <ul className={s.datasetList}>
        {visibleDatasets.map((dataset) => (
          <li key={dataset.id} className={s.datasetItem}>
            <label>
              <input
                type="radio"
                name="evaluation-dataset"
                checked={dataset.id === selectedId}
                onChange={() => onSelect(dataset.id)}
              />
              <span className={s.datasetName}>{dataset.name}</span>
              <span className={s.datasetMeta}>
                {dataset.query_count} queries · created {formatDate(dataset.created_at)}
              </span>
            </label>
            <div className={s.datasetActions}>
              <Button
                variant="ghost"
                size="sm"
                aria-label={`View dataset ${dataset.name}`}
                onClick={() => setDetailId(dataset.id)}
              >
                View
              </Button>
              <Button
                variant="ghost"
                size="sm"
                aria-label={`Download dataset ${dataset.name} as JSON`}
                disabled={download.isPending}
                loading={download.isPending && download.variables === dataset.id}
                onClick={() => download.mutate(dataset.id)}
              >
                Download
              </Button>
              <Button
                variant="ghost"
                size="sm"
                aria-label={`Delete dataset ${dataset.name}`}
                onClick={() => setToDelete(dataset)}
              >
                Delete
              </Button>
            </div>
          </li>
        ))}
      </ul>
      {detailId && (
        <DatasetDetailsDialog datasetId={detailId} onClose={() => setDetailId(undefined)} />
      )}
      {toDelete && (
        <ConfirmDialog
          title="Delete dataset"
          danger
          confirmLabel="Delete dataset"
          busy={remove.isPending}
          message={`Delete “${toDelete.name}”? Past evaluation runs stay in the history, but you will not be able to re-run this dataset.`}
          onConfirm={() => remove.mutate(toDelete.id)}
          onCancel={() => setToDelete(null)}
        />
      )}
    </Card>
  )
}
