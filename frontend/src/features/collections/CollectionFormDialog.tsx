import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { FormDialog } from '../../components/common/Dialog'
import { Field, TextArea, TextInput } from '../../components/common/Form'
import { errorMessage } from '../../components/feedback/feedback'
import { useToast } from '../../components/feedback/toast'
import { COLLECTION_DATA_KEYS, useInvalidate } from '../../hooks/invalidation'
import { ApiError } from '../../services/api-client'
import { collectionsApi } from '../../services/endpoints'
import type { Collection } from '../../types/api'
import s from './collections.module.css'

interface CollectionFormDialogProps {
  /** Present when editing; omitted when creating. */
  collection?: Collection
  initialName?: string
  onClose: () => void
}

export function CollectionFormDialog({
  collection,
  initialName = '',
  onClose,
}: CollectionFormDialogProps) {
  const refresh = useInvalidate(COLLECTION_DATA_KEYS)
  const toast = useToast()
  const [name, setName] = useState(collection?.name ?? initialName)
  const [description, setDescription] = useState(collection?.description ?? '')
  const [nameError, setNameError] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)

  const mutation = useMutation({
    mutationFn: (body: { name: string; description: string | null }) =>
      collection ? collectionsApi.update(collection.id, body) : collectionsApi.create(body),
    onSuccess: async (saved) => {
      await refresh()
      toast.success(collection ? `Saved “${saved.name}”` : `Created collection “${saved.name}”`)
      onClose()
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) {
        setNameError(error.message || 'A collection with this name already exists.')
      } else {
        setFormError(errorMessage(error))
      }
    },
  })

  const submit = () => {
    const trimmed = name.trim()
    setFormError(null)
    if (!trimmed) {
      setNameError('Enter a name for the collection.')
      return
    }
    setNameError(null)
    mutation.mutate({ name: trimmed, description: description.trim() || null })
  }

  return (
    <FormDialog
      title={collection ? 'Edit collection' : 'New collection'}
      submitLabel={collection ? 'Save changes' : 'Create collection'}
      busy={mutation.isPending}
      onSubmit={submit}
      onClose={onClose}
    >
      <Field label="Name" error={nameError}>
        {(id) => (
          <TextInput
            id={id}
            value={name}
            maxLength={120}
            onChange={(event) => {
              setName(event.target.value)
              setNameError(null)
            }}
            aria-invalid={nameError ? true : undefined}
          />
        )}
      </Field>
      <Field label="Description (optional)">
        {(id) => (
          <TextArea
            id={id}
            rows={3}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        )}
      </Field>
      {formError && (
        <div className={s.formError} role="alert">
          {formError}
        </div>
      )}
    </FormDialog>
  )
}
