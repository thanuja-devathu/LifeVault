import { useRef, useState } from 'react'
import type { ChangeEvent, DragEvent } from 'react'
import { ACCEPTED_EXTENSIONS } from '../../utils/files'
import s from './upload.module.css'

const ACCEPT_ATTR = ACCEPTED_EXTENSIONS.map((ext) => `.${ext}`).join(',')

interface DropzoneProps {
  maxMb: number
  onFiles: (files: File[]) => void
}

export function Dropzone({ maxMb, onFiles }: DropzoneProps) {
  const [dragging, setDragging] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  const onPick = (event: ChangeEvent<HTMLInputElement>) => {
    onFiles(Array.from(event.target.files ?? []))
    event.target.value = ''
  }
  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    setDragging(false)
    onFiles(Array.from(event.dataTransfer.files))
  }

  return (
    <div
      className={`${s.dropzone} ${dragging ? s.dropzoneActive : ''}`}
      onDragOver={(event) => {
        event.preventDefault()
        setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
      data-testid="dropzone"
    >
      <div className={s.dropIcon} aria-hidden="true">
        ⬆
      </div>
      <p className={s.dropTitle}>Drag and drop files here</p>
      <p className="muted">
        or{' '}
        <button type="button" className={s.browse} onClick={() => inputRef.current?.click()}>
          browse
        </button>
      </p>
      <input
        ref={inputRef}
        type="file"
        multiple
        accept={ACCEPT_ATTR}
        className="sr-only"
        tabIndex={-1}
        aria-label="Choose files to upload"
        onChange={onPick}
      />
      <p className={s.formats}>
        Supported formats: PDF, PNG, JPG/JPEG, DOCX, TXT, CSV, XLSX (max {maxMb} MB per file)
      </p>
    </div>
  )
}
