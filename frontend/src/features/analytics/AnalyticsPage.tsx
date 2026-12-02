import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Button } from '../../components/common/Button'
import { Card } from '../../components/common/Form'
import {
  EmptyState,
  ErrorState,
  PageHeader,
  SkeletonRows,
} from '../../components/feedback/feedback'
import { queryKeys, useSettings } from '../../hooks/queries'
import { analyticsApi, evaluationApi } from '../../services/endpoints'
import { formatBytes } from '../../utils/format'
import s from './analytics.module.css'
import { NewDatasetDialog } from './NewDatasetDialog'
import { ResultsPanel } from './ResultsPanel'
import { DatasetList } from './DatasetList'
import { RunControls } from './RunControls'
import { RunHistory } from './RunHistory'

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className={s.stat}>
      <div className={s.statLabel}>{label}</div>
      <div className={s.statValue}>{value}</div>
    </div>
  )
}

export function AnalyticsPage() {
  const overview = useQuery({
    queryKey: queryKeys.analyticsOverview,
    queryFn: analyticsApi.overview,
  })
  const datasetsQuery = useQuery({
    queryKey: queryKeys.analyticsDatasets,
    queryFn: async () => (await evaluationApi.datasets()).items,
  })
  const runsQuery = useQuery({
    queryKey: queryKeys.analyticsRuns,
    queryFn: async () => (await evaluationApi.runs(20)).items,
  })
  const settings = useSettings()

  const [dialogOpen, setDialogOpen] = useState(false)
  const [chosenDataset, setChosenDataset] = useState<string>()
  const [chosenRun, setChosenRun] = useState<string>()

  const datasets = datasetsQuery.data ?? []
  const runs = [...(runsQuery.data ?? [])].sort((left, right) =>
    right.created_at.localeCompare(left.created_at),
  )
  const selectedDataset = datasets.find((dataset) => dataset.id === chosenDataset) ?? datasets[0]
  const selectedRun = runs.find((run) => run.id === chosenRun) ?? runs[0]
  const overviewData = overview.data

  return (
    <div className={s.stack}>
      <PageHeader
        title="Retrieval Evaluation"
        subtitle="Compare how well each search method finds the right files. Every number below is computed from a labelled evaluation set that you provide — nothing is estimated or pre-filled."
        actions={<Button onClick={() => setDialogOpen(true)}>+ New dataset</Button>}
        actionsBesideSubtitle
      />

      {overviewData && (
        <section aria-label="Corpus and evaluation overview">
          <div className={s.stats}>
            <Stat label="Documents" value={overviewData.documents.toLocaleString()} />
            <Stat label="Chunks" value={overviewData.chunks.toLocaleString()} />
            <Stat label="Embedding model" value={overviewData.index.embedding_model_id ?? '—'} />
            <Stat
              label="Dimension"
              value={
                overviewData.index.dimension !== null ? String(overviewData.index.dimension) : '—'
              }
            />
            <Stat label="Index version" value={overviewData.index.version ?? '—'} />
            <Stat label="Storage used" value={formatBytes(overviewData.storage_used_bytes)} />
          </div>
        </section>
      )}

      {datasetsQuery.isPending ? (
        <SkeletonRows rows={3} height={90} />
      ) : datasetsQuery.isError ? (
        <ErrorState
          error={datasetsQuery.error}
          title="Could not load evaluation datasets"
          onRetry={() => datasetsQuery.refetch()}
        />
      ) : (
        <div className={selectedDataset ? s.evaluationControls : undefined}>
          {selectedDataset && (
            <RunControls
              dataset={selectedDataset}
              rerankerEnabled={settings.data?.indexing.reranker_enabled ?? false}
              onRunComplete={(run) => setChosenRun(run.id)}
            />
          )}
          <DatasetList
            datasets={datasets}
            selectedId={selectedDataset?.id}
            onSelect={setChosenDataset}
            onCreate={() => setDialogOpen(true)}
          />
        </div>
      )}

      {datasets.length > 0 &&
        (runsQuery.isPending ? (
          <SkeletonRows rows={2} height={120} />
        ) : runsQuery.isError ? (
          <ErrorState
            error={runsQuery.error}
            title="Could not load evaluation runs"
            onRetry={() => runsQuery.refetch()}
          />
        ) : selectedRun ? (
          <>
            <ResultsPanel key={selectedRun.id} run={selectedRun} />
            <RunHistory runs={runs} selectedId={selectedRun.id} onSelect={setChosenRun} />
          </>
        ) : (
          <Card>
            <EmptyState title="No evaluation runs yet">
              Choose a dataset and run an evaluation to see Precision, Recall, MRR and latency.
            </EmptyState>
          </Card>
        ))}

      {dialogOpen && (
        <NewDatasetDialog
          onClose={() => setDialogOpen(false)}
          onCreated={(dataset) => {
            setChosenDataset(dataset.id)
            setDialogOpen(false)
          }}
        />
      )}
    </div>
  )
}
