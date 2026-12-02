import { useState } from 'react'
import { FormDialog } from '../../components/common/Dialog'
import { Field, TextInput } from '../../components/common/Form'
import { errorMessage } from '../../components/feedback/feedback'
import type { DocumentOut } from '../../types/api'
import { MAX_DISPLAY_NAME_LENGTH, validateDisplayName } from './rename-validation'
import { useRenameFile } from './useFileMutations'

interface RenameFileDialogProps {
  doc: Pick<DocumentOut, 'id' | 'original_filename'>
  onClose: () => void
}

export function RenameFileDialog({ doc, onClose }: RenameFileDialogProps) {
  const [name, setName] = useState(doc.original_filename)
  const [error, setError] = useState<string | null>(null)
  const rename = useRenameFile()

  const submit = () => {
    const invalid = validateDisplayName(doc.original_filename, name)
    setError(invalid)
    if (invalid) return
    rename.mutate(
      { doc, displayName: name.trim() },
      { onSuccess: onClose, onError: (caughtError) => setError(errorMessage(caughtError)) },
    )
  }

  return (
    <FormDialog
      title="Rename file"
      submitLabel="Rename"
      busy={rename.isPending}
      submitDisabled={name.trim() === doc.original_filename}
      onSubmit={submit}
      onClose={onClose}
    >
      <Field label="File name" hint="The file extension must stay the same." error={error}>
        {(id) => (
          <TextInput
            id={id}
            value={name}
            maxLength={MAX_DISPLAY_NAME_LENGTH}
            onChange={(caughtError) => {
              setName(caughtError.target.value)
              setError(null)
            }}
            aria-invalid={error ? true : undefined}
          />
        )}
      </Field>
    </FormDialog>
  )
}
