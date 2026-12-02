import { useMutation, useQuery } from '@tanstack/react-query'
import { useCallback, useState } from 'react'
import { Button } from '../../components/common/Button'
import { Dialog } from '../../components/common/Dialog'
import { Field, TextArea } from '../../components/common/Form'
import { ErrorState, SkeletonRows, errorMessage } from '../../components/feedback/feedback'
import { useToast } from '../../components/feedback/toast'
import { ANALYTICS_DATA_KEYS, useInvalidate } from '../../hooks/invalidation'
import { queryKeys } from '../../hooks/queries'
import { evaluationApi } from '../../services/endpoints'
import type { EvalDatasetInput } from '../../types/api'
import s from './analytics.module.css'
import { parseDatasetJson, serializeDataset } from './dataset-validation'

export function DatasetDetailsDialog({
  datasetId,
  onClose,
}: {
  datasetId: string
  onClose: () => void
}) {
  const refresh = useInvalidate(ANALYTICS_DATA_KEYS)
  const toast = useToast()
  const detail = useQuery({
    queryKey: [...queryKeys.analyticsDatasets, datasetId],
    queryFn: async () => {
      const dataset = await evaluationApi.dataset(datasetId)
      return { dataset, json: serializeDataset(dataset) }
    },
  })
  const [draft, setDraft] = useState<string | null>(null)
  const [errors, setErrors] = useState<string[]>([])
  const update = useMutation({
    mutationFn: (body: EvalDatasetInput) => evaluationApi.updateDataset(datasetId, body),
    onSuccess: async () => {
      await refresh()
      setDraft(null)
      toast.success('Dataset updated')
    },
    onError: (error) => setErrors([errorMessage(error)]),
  })
  const close = useCallback(() => {
    if (!update.isPending) onClose()
  }, [onClose, update.isPending])
  const editing = draft !== null

  const save = () => {
    if (draft === null || update.isPending) return
    const result = parseDatasetJson(draft)
    if (!result.ok) {
      setErrors(result.errors)
      return
    }
    setErrors([])
    update.mutate(result.dataset)
  }

  return (
    <Dialog
      title={editing ? 'Edit dataset' : 'Dataset details'}
      onClose={close}
      wide
      actions={
        <>
          <Button
            variant="secondary"
            disabled={update.isPending}
            onClick={() => {
              if (!editing) {
                close()
              } else {
                setErrors([])
                setDraft(null)
              }
            }}
          >
            {editing ? 'Cancel edit' : 'Close'}
          </Button>
          {editing ? (
            <Button onClick={save} loading={update.isPending}>
              Save changes
            </Button>
          ) : detail.data && !detail.isError ? (
            <Button onClick={() => setDraft(detail.data.json)}>Edit JSON</Button>
          ) : null}
        </>
      }
    >
      {editing ? (
        <>
          <p className={s.explain}>
            Edit the dataset name, queries, filters, or relevance labels. Changes apply to future
            runs only.
          </p>
          <Field label="Dataset JSON">
            {(id) => (
              <TextArea
                id={id}
                className={s.mono}
                rows={14}
                spellCheck={false}
                disabled={update.isPending}
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
              />
            )}
          </Field>
          {errors.length > 0 && (
            <ul className={s.errors} role="alert">
              {errors.map((error, index) => (
                <li key={index}>{error}</li>
              ))}
            </ul>
          )}
        </>
      ) : detail.isPending ? (
        <SkeletonRows rows={2} height={50} />
      ) : detail.isError ? (
        <ErrorState
          title="Could not load dataset details"
          error={detail.error}
          onRetry={() => detail.refetch()}
        />
      ) : (
        <>
          <h3 className={s.datasetName}>{detail.data.dataset.name}</h3>
          {detail.data.dataset.description && <p>{detail.data.dataset.description}</p>}
          <ol className={s.datasetQueries}>
            {detail.data.dataset.queries?.map((query) => (
              <li key={query.id}>
                <strong>{query.query}</strong>
                <p className={s.datasetMeta}>
                  {query.category && `${query.category} · `}
                  {query.relevant_document_ids.length} document labels ·{' '}
                  {query.relevant_filenames.length} stable filenames ·{' '}
                  {query.relevant_chunk_ids.length} chunk labels
                </p>
                {query.notes && <p>{query.notes}</p>}
              </li>
            ))}
          </ol>
          <details>
            <summary>View full dataset JSON</summary>
            <pre className={s.datasetJson}>{detail.data.json}</pre>
          </details>
        </>
      )}
    </Dialog>
  )
}
