import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import type { ChangeEvent } from 'react'
import { Button } from '../../components/common/Button'
import { Dialog } from '../../components/common/Dialog'
import { Field, TextArea, TextInput } from '../../components/common/Form'
import { useToast } from '../../components/feedback/toast'
import { ANALYTICS_DATA_KEYS, useInvalidate } from '../../hooks/invalidation'
import { ApiError } from '../../services/api-client'
import { evaluationApi } from '../../services/endpoints'
import type { EvalDataset, EvalDatasetInput } from '../../types/api'
import s from './analytics.module.css'
import {
  DATASET_JSON_EXAMPLE,
  buildDatasetFromRows,
  parseDatasetJson,
  type DatasetFormRow,
} from './dataset-validation'

type Tab = 'json' | 'form'

function serverErrors(error: unknown): string[] {
  if (error instanceof ApiError) {
    const lines = [error.message]
    if (Array.isArray(error.details)) {
      for (const detail of error.details) if (typeof detail === 'string') lines.push(detail)
    }
    return lines
  }
  return [error instanceof Error ? error.message : 'Could not create the dataset.']
}

export function NewDatasetDialog({
  onClose,
  onCreated,
}: {
  onClose: () => void
  onCreated: (dataset: EvalDataset) => void
}) {
  const refresh = useInvalidate(ANALYTICS_DATA_KEYS)
  const toast = useToast()
  const [tab, setTab] = useState<Tab>('json')
  const [jsonText, setJsonText] = useState('')
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [rows, setRows] = useState<DatasetFormRow[]>([{ query: '', filenames: '' }])
  const [errors, setErrors] = useState<string[]>([])
  const [warnings, setWarnings] = useState<string[]>([])

  const create = useMutation({
    mutationFn: (body: EvalDatasetInput) => evaluationApi.createDataset(body),
    onSuccess: async (dataset) => {
      await refresh()
      toast.success(`Created dataset “${dataset.name}” with ${dataset.query_count} queries`)
      onCreated(dataset)
    },
    onError: (error) => setErrors(serverErrors(error)),
  })

  const onFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return
    setJsonText(await file.text())
    setErrors([])
    setWarnings([])
  }

  const submit = () => {
    setErrors([])
    if (tab === 'json') {
      const result = parseDatasetJson(jsonText)
      if (!result.ok) {
        setErrors(result.errors)
        setWarnings([])
        return
      }
      setWarnings(result.warnings)
      create.mutate(result.dataset)
    } else {
      const result = buildDatasetFromRows(name, description, rows)
      if (!result.ok) {
        setErrors(result.errors)
        return
      }
      create.mutate(result.dataset)
    }
  }

  const updateRow = (index: number, patch: Partial<DatasetFormRow>) =>
    setRows((prev) => prev.map((row, i) => (i === index ? { ...row, ...patch } : row)))

  return (
    <Dialog
      title="New dataset"
      onClose={onClose}
      wide
      actions={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} loading={create.isPending}>
            Create dataset
          </Button>
        </>
      }
    >
      <p className={s.explain}>
        A dataset is a list of queries you write, each labelled with the files that should be found.
        Filenames must match files you have uploaded.
      </p>
      <div className={s.tabs} role="group" aria-label="Dataset input method">
        <button
          type="button"
          className={s.segment}
          aria-pressed={tab === 'json'}
          onClick={() => {
            setTab('json')
            setErrors([])
          }}
        >
          Import JSON
        </button>
        <button
          type="button"
          className={s.segment}
          aria-pressed={tab === 'form'}
          onClick={() => {
            setTab('form')
            setErrors([])
          }}
        >
          Build manually
        </button>
      </div>

      {tab === 'json' ? (
        <div style={{ display: 'grid', gap: 12 }}>
          <Field label="JSON file" hint="Choose a .json file or paste the JSON below.">
            {(id) => (
              <input id={id} type="file" accept="application/json,.json" onChange={onFile} />
            )}
          </Field>
          <Field label="Dataset JSON">
            {(id) => (
              <TextArea
                id={id}
                rows={10}
                className={s.mono}
                spellCheck={false}
                placeholder={DATASET_JSON_EXAMPLE}
                value={jsonText}
                onChange={(event) => setJsonText(event.target.value)}
              />
            )}
          </Field>
        </div>
      ) : (
        <div style={{ display: 'grid', gap: 12 }}>
          <Field label="Dataset name">
            {(id) => (
              <TextInput id={id} value={name} onChange={(event) => setName(event.target.value)} />
            )}
          </Field>
          <Field label="Description (optional)">
            {(id) => (
              <TextInput
                id={id}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
              />
            )}
          </Field>
          <div className={s.rows}>
            {rows.map((row, index) => (
              <div className={s.row} key={index}>
                <Field label={`Query ${index + 1}`}>
                  {(id) => (
                    <TextArea
                      id={id}
                      rows={2}
                      value={row.query}
                      onChange={(event) => updateRow(index, { query: event.target.value })}
                    />
                  )}
                </Field>
                <Field
                  label={`Relevant filenames ${index + 1}`}
                  hint="Separate with commas or new lines."
                >
                  {(id) => (
                    <TextArea
                      id={id}
                      rows={2}
                      value={row.filenames}
                      onChange={(event) => updateRow(index, { filenames: event.target.value })}
                    />
                  )}
                </Field>
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={`Remove row ${index + 1}`}
                  disabled={rows.length === 1}
                  onClick={() => setRows((prev) => prev.filter((_, i) => i !== index))}
                  style={{ marginTop: 22 }}
                >
                  Remove
                </Button>
              </div>
            ))}
          </div>
          <div>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setRows((prev) => [...prev, { query: '', filenames: '' }])}
            >
              + Add query
            </Button>
          </div>
        </div>
      )}

      {warnings.length > 0 && (
        <ul className={s.warnings}>
          {warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}
      {errors.length > 0 && (
        <ul className={s.errors} role="alert">
          {errors.map((error, i) => (
            <li key={i}>{error}</li>
          ))}
        </ul>
      )}
    </Dialog>
  )
}
