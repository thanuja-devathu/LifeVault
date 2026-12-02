import { useState } from 'react'
import type { FormEvent } from 'react'
import { Button } from '../../components/common/Button'
import { Card, Field, TextInput } from '../../components/common/Form'
import { ErrorState, SkeletonRows } from '../../components/feedback/feedback'
import { useToast } from '../../components/feedback/toast'
import { useSettings } from '../../hooks/queries'
import { ToggleRow } from './controls'
import {
  LIMITS,
  diffIndexing,
  fromForm,
  needsReindex,
  toForm,
  validateIndexing,
  type IndexingErrors,
  type IndexingForm,
  type IndexingSettings,
} from './indexing-validation'
import { ReindexRequiredDialog } from './ReindexRequiredDialog'
import s from './settings.module.css'
import { useSaveIndexing } from './useSaveIndexing'

type PendingSave = { changes: Partial<IndexingSettings> } | null

function IndexingFormView({ saved }: { saved: IndexingSettings }) {
  const toast = useToast()
  const [form, setForm] = useState<IndexingForm>(() => toForm(saved))
  const [errors, setErrors] = useState<IndexingErrors>({})
  const [pending, setPending] = useState<PendingSave>(null)
  const [warnings, setWarnings] = useState<string[]>([])

  const set = <K extends keyof IndexingForm>(key: K, value: IndexingForm[K]) => {
    setForm((prev) => ({ ...prev, [key]: value }))
    setErrors((prev) => ({ ...prev, [key]: undefined }))
  }

  const save = useSaveIndexing({
    onSaved: (response) => {
      setWarnings(response.warnings)
      setForm(toForm(response.settings.indexing))
      setPending(null)
    },
    onFailed: () => setPending(null),
  })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const found = validateIndexing(form)
    setErrors(found)
    if (Object.keys(found).length > 0) return
    const changes = diffIndexing(saved, fromForm(form))
    if (Object.keys(changes).length === 0) {
      toast.info('No changes to save')
      return
    }
    if (needsReindex(changes)) setPending({ changes })
    else save.mutate({ changes, reindex: false })
  }

  const dirty = Object.keys(diffIndexing(saved, fromForm(form))).length > 0

  const numberField = (
    key:
      | 'chunk_target_tokens'
      | 'chunk_overlap_tokens'
      | 'embedding_batch_size'
      | 'ingestion_workers'
      | 'max_upload_mb',
    label: string,
    hint?: string,
  ) => (
    <Field label={label} hint={hint} error={errors[key]}>
      {(id) => (
        <TextInput
          id={id}
          type="number"
          inputMode="numeric"
          min={key in LIMITS ? LIMITS[key as keyof typeof LIMITS].min : 0}
          value={form[key]}
          onChange={(event) => set(key, event.target.value)}
          aria-invalid={errors[key] ? true : undefined}
        />
      )}
    </Field>
  )

  return (
    <Card className={s.panel}>
      <h2 className={s.panelTitle}>Indexing</h2>
      <form onSubmit={submit} noValidate className={s.stack}>
        <Field
          label="Embedding model ID"
          hint="A Hugging Face model ID. Changing it requires re-indexing every file."
          error={errors.embedding_model_id}
        >
          {(id) => (
            <TextInput
              id={id}
              value={form.embedding_model_id}
              onChange={(event) => set('embedding_model_id', event.target.value)}
              aria-invalid={errors.embedding_model_id ? true : undefined}
            />
          )}
        </Field>
        <div className={s.formGrid}>
          {numberField('chunk_target_tokens', 'Chunk target size (tokens)')}
          {numberField('chunk_overlap_tokens', 'Chunk overlap (tokens)')}
          {numberField('embedding_batch_size', 'Embedding batch size')}
          {numberField(
            'ingestion_workers',
            'Worker count',
            'Takes effect after the backend restarts.',
          )}
          {numberField('max_upload_mb', 'Max upload size (MB)')}
        </div>
        <ToggleRow
          label="Enable OCR"
          description="Extract text from images and scanned pages."
          checked={form.ocr_enabled}
          onChange={(enabled) => set('ocr_enabled', enabled)}
        />
        {form.ocr_enabled && (
          <Field
            label="OCR languages"
            hint="Tesseract language codes joined with +, e.g. eng+deu."
            error={errors.ocr_languages}
          >
            {(id) => (
              <TextInput
                id={id}
                value={form.ocr_languages}
                onChange={(event) => set('ocr_languages', event.target.value)}
                aria-invalid={errors.ocr_languages ? true : undefined}
              />
            )}
          </Field>
        )}
        <ToggleRow
          label="Enable reranker"
          description="Adds the Hybrid + Reranker search mode. Slower, usually more precise."
          checked={form.reranker_enabled}
          onChange={(enabled) => set('reranker_enabled', enabled)}
        />
        {form.reranker_enabled && (
          <Field label="Reranker model ID" error={errors.reranker_model_id}>
            {(id) => (
              <TextInput
                id={id}
                value={form.reranker_model_id}
                onChange={(event) => set('reranker_model_id', event.target.value)}
                aria-invalid={errors.reranker_model_id ? true : undefined}
              />
            )}
          </Field>
        )}

        {warnings.length > 0 && (
          <ul className={s.warnList} aria-label="Warnings from the backend">
            {warnings.map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
        )}

        <div className={s.formActions}>
          <Button type="submit" loading={save.isPending && !pending} disabled={!dirty}>
            Save changes
          </Button>
          <Button
            variant="secondary"
            disabled={!dirty}
            onClick={() => {
              setForm(toForm(saved))
              setErrors({})
            }}
          >
            Reset
          </Button>
        </div>
      </form>

      {pending && (
        <ReindexRequiredDialog
          busy={save.isPending}
          onCancel={() => setPending(null)}
          onSaveOnly={() => save.mutate({ changes: pending.changes, reindex: false })}
          onSaveAndReindex={() => save.mutate({ changes: pending.changes, reindex: true })}
        />
      )}
    </Card>
  )
}

export function IndexingSection() {
  const settings = useSettings()
  if (settings.isPending) return <SkeletonRows rows={5} height={48} />
  if (settings.isError) {
    return (
      <ErrorState
        error={settings.error}
        title="Could not load settings"
        onRetry={() => settings.refetch()}
      />
    )
  }
  return <IndexingFormView saved={settings.data.indexing} />
}
