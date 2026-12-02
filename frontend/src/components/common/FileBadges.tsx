import type { ReactNode } from 'react'
import type { FileStatus } from '../../types/api'
import s from './ui.module.css'

const ICON_COLORS: Record<string, { color: string; label: string }> = {
  pdf: { color: 'var(--color-pdf)', label: 'PDF' },
  png: { color: 'var(--color-image)', label: 'PNG' },
  jpg: { color: 'var(--color-image)', label: 'JPG' },
  jpeg: { color: 'var(--color-image)', label: 'JPG' },
  docx: { color: 'var(--color-docx)', label: 'DOCX' },
  txt: { color: 'var(--color-txt)', label: 'TXT' },
  csv: { color: 'var(--color-sheet)', label: 'CSV' },
  xlsx: { color: 'var(--color-sheet)', label: 'XLSX' },
}

export function FileTypeIcon({ extension }: { extension: string }) {
  const meta = ICON_COLORS[extension.toLowerCase()] ?? {
    color: 'var(--color-txt)',
    label: extension.toUpperCase().slice(0, 4),
  }
  return (
    <span className={s.fileIcon} style={{ background: meta.color }} aria-hidden="true">
      {meta.label}
    </span>
  )
}

const STATUS_TEXT: Record<FileStatus, string> = {
  queued: 'Queued',
  validating: 'Validating',
  extracting: 'Extracting',
  chunking: 'Chunking',
  embedding: 'Embedding',
  indexing: 'Indexing',
  indexed: 'Indexed',
  failed: 'Failed',
  deleting: 'Deleting',
}

export function isTerminalStatus(status: FileStatus): boolean {
  return status === 'indexed' || status === 'failed'
}

export function StatusBadge({ status }: { status: FileStatus }) {
  const variant =
    status === 'indexed'
      ? s.badgeSuccess
      : status === 'failed'
        ? s.badgeDanger
        : status === 'queued' || status === 'deleting'
          ? s.badgeMuted
          : ''
  return (
    <span className={`${s.badge} ${variant}`}>
      {!isTerminalStatus(status) && status !== 'queued' && (
        <span className={s.spinner} style={{ width: 10, height: 10 }} aria-hidden="true" />
      )}
      {STATUS_TEXT[status]}
    </span>
  )
}

export function Badge({
  children,
  tone = 'default',
}: {
  children: ReactNode
  tone?: 'default' | 'success' | 'danger' | 'warning' | 'muted'
}) {
  const toneClass = {
    default: '',
    success: s.badgeSuccess,
    danger: s.badgeDanger,
    warning: s.badgeWarning,
    muted: s.badgeMuted,
  }[tone]
  return <span className={`${s.badge} ${toneClass}`}>{children}</span>
}
