import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Button } from '../../components/common/Button'
import { Card, Field, TextInput } from '../../components/common/Form'
import { errorMessage } from '../../components/feedback/feedback'
import { useToast } from '../../components/feedback/toast'
import { ANALYTICS_DATA_KEYS, useInvalidate } from '../../hooks/invalidation'
import { useSelection } from '../../hooks/useSelection'
import { evaluationApi } from '../../services/endpoints'
import type { EvalDataset, EvalRun, SearchMode } from '../../types/api'
import s from './analytics.module.css'
import { METHOD_LABELS, METHOD_ORDER } from './evaluation-logic'

const MAX_K = 50
const DEFAULT_METHODS: SearchMode[] = ['keyword', 'semantic', 'hybrid']

interface RunControlsProps {
  dataset: EvalDataset | undefined
  rerankerEnabled: boolean
  onRunComplete: (run: EvalRun) => void
}

export function RunControls({ dataset, rerankerEnabled, onRunComplete }: RunControlsProps) {
  const refresh = useInvalidate(ANALYTICS_DATA_KEYS)
  const toast = useToast()
  const [kText, setKText] = useState('5')
  const methods = useSelection<SearchMode>(DEFAULT_METHODS)
  const [error, setError] = useState<string | null>(null)

  const cutoff = Number(kText)
  const kValid = Number.isInteger(cutoff) && cutoff >= 1 && cutoff <= MAX_K
  const selectedMethods = METHOD_ORDER.filter(
    (methodOrder) =>
      methods.isSelected(methodOrder) && (methodOrder !== 'hybrid_rerank' || rerankerEnabled),
  )

  const run = useMutation({
    mutationFn: (datasetId: string) =>
      evaluationApi.createRun({ dataset_id: datasetId, k: cutoff, methods: selectedMethods }),
    onSuccess: async (result) => {
      await refresh()
      toast.success(`Evaluation finished for “${result.dataset_name}”`)
      onRunComplete(result)
    },
    onError: (caughtError) => {
      setError(errorMessage(caughtError))
      toast.error(errorMessage(caughtError))
    },
  })

  const canRun = Boolean(dataset) && kValid && selectedMethods.length > 0

  return (
    <Card>
      <h2 className={s.sectionTitle}>Run evaluation</h2>
      <form
        className={s.runForm}
        onSubmit={(caughtError) => {
          caughtError.preventDefault()
          if (!canRun || !dataset || run.isPending) return
          setError(null)
          run.mutate(dataset.id)
        }}
      >
        <div className={s.runRow}>
          <div>
            <div className={s.datasetMeta}>Selected dataset</div>
            <p className={s.datasetName}>{dataset?.name}</p>
            <p className={s.datasetMeta}>To change it, select a row in Datasets.</p>
          </div>
          <Field label="K" error={kValid ? null : `Enter a whole number from 1 to ${MAX_K}.`}>
            {(id) => (
              <TextInput
                id={id}
                type="number"
                min={1}
                max={MAX_K}
                value={kText}
                onChange={(caughtError) => setKText(caughtError.target.value)}
              />
            )}
          </Field>
        </div>
        <fieldset className={s.methods}>
          <legend>Methods</legend>
          {METHOD_ORDER.map((methodOrder) => {
            const disabled = methodOrder === 'hybrid_rerank' && !rerankerEnabled
            return (
              <label key={methodOrder} className={s.methodOption}>
                <input
                  type="checkbox"
                  checked={!disabled && methods.isSelected(methodOrder)}
                  disabled={disabled}
                  onChange={() => methods.toggle(methodOrder)}
                />
                {METHOD_LABELS[methodOrder]}
                {disabled && (
                  <span className={s.datasetMeta}>
                    (enable the reranker in Settings → Indexing)
                  </span>
                )}
              </label>
            )
          })}
        </fieldset>
        {error && (
          <div className={s.errors} role="alert" style={{ listStyle: 'none', paddingLeft: 14 }}>
            {error}
          </div>
        )}
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <Button type="submit" disabled={!canRun} loading={run.isPending}>
            {run.isPending ? 'Running…' : 'Run evaluation'}
          </Button>
          {run.isPending && (
            <span className={s.explain} role="status">
              Running every query against every selected method. This can take a while.
            </span>
          )}
        </div>
      </form>
    </Card>
  )
}
