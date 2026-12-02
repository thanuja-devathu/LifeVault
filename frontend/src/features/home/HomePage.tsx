import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Button } from '../../components/common/Button'
import { FileTypeIcon, StatusBadge } from '../../components/common/FileBadges'
import { EmptyState, ErrorState, Skeleton } from '../../components/feedback/feedback'
import { Icon } from '../../components/layout/Icon'
import type { IconName } from '../../components/layout/Icon'
import { useDashboardSummary } from '../../hooks/queries'
import type { DashboardSummary } from '../../types/api'
import { fileTypeLabel, formatBytes, formatRelative } from '../../utils/format'
import { SearchBox } from '../search/SearchBox'
import s from './home.module.css'

const INDEX_STATUS_TEXT: Record<DashboardSummary['index_status'], string> = {
  empty: 'No files yet',
  idle: 'Up to date',
  indexing: 'Indexing…',
  error: 'Needs attention',
}

function indexSubtitle(summary: DashboardSummary): string {
  if (summary.files_in_progress > 0) return `${summary.files_in_progress} in progress`
  if (summary.last_indexed_at) return `Last indexed ${formatRelative(summary.last_indexed_at)}`
  return 'Nothing indexed yet'
}

function StatCard({
  icon,
  label,
  value,
  sub,
  to,
}: {
  icon: IconName
  label: string
  value: string
  sub?: string
  to?: string
}) {
  const contents = (
    <>
      <span className={s.statIcon}>
        <Icon name={icon} size={20} />
      </span>
      <div className={s.statBody}>
        <span className={s.statValue}>{value}</span>
        <span className={s.statLabel}>{label}</span>
        {sub && <span className={s.statSub}>{sub}</span>}
      </div>
    </>
  )
  return to ? (
    <Link to={to} className={`${s.stat} ${s.statLink}`} aria-label="Open storage settings">
      {contents}
    </Link>
  ) : (
    <div className={s.stat}>{contents}</div>
  )
}

function SummaryCards({ summary }: { summary: DashboardSummary }) {
  const storage = summary.storage_budget_bytes
    ? `of ${formatBytes(summary.storage_budget_bytes)}`
    : undefined
  return (
    <section className={s.cards} aria-label="Library summary">
      <StatCard
        icon="files"
        label="Files Indexed"
        value={summary.files_indexed.toLocaleString()}
        sub={summary.files_failed > 0 ? `${summary.files_failed} failed` : undefined}
      />
      <StatCard
        icon="collections"
        label="Text Chunks"
        value={summary.text_chunks.toLocaleString()}
      />
      <StatCard
        icon="analytics"
        label="Storage Used"
        value={formatBytes(summary.storage_used_bytes)}
        sub={storage}
        to="/settings/storage"
      />
      <StatCard
        icon="settings"
        label="Indexing Status"
        value={INDEX_STATUS_TEXT[summary.index_status]}
        sub={indexSubtitle(summary)}
      />
    </section>
  )
}

function RecentFiles({ summary }: { summary: DashboardSummary }) {
  const files = summary.recent_files
  return (
    <section aria-labelledby="recent-files-heading">
      <div className={s.sectionHead}>
        <h2 id="recent-files-heading">Recent Files</h2>
        {files.length > 0 && <Link to="/files">View All →</Link>}
      </div>
      {files.length === 0 ? (
        <div className={s.empty}>
          <EmptyState
            title="Add your first files"
            action={
              <Link to="/files/upload">
                <Button>Upload files</Button>
              </Link>
            }
          >
            Upload PDFs, images, Word documents, spreadsheets or text notes. LifeVault extracts and
            indexes their text on this device so you can search them right away.
          </EmptyState>
        </div>
      ) : (
        <ul className={s.fileList}>
          {files.map((file) => (
            <li key={file.id} className={s.fileRow}>
              <FileTypeIcon extension={file.extension} />
              <div className={s.fileMain}>
                <div className={s.fileName} title={file.original_filename}>
                  {file.original_filename}
                </div>
                <div className={s.fileMeta}>
                  {fileTypeLabel(file.extension)} · {formatBytes(file.file_size_bytes)}
                </div>
              </div>
              <span className={s.fileDate}>{formatRelative(file.created_at)}</span>
              <StatusBadge status={file.status} />
              <Link to={`/documents/${file.id}`} aria-label={`Open ${file.original_filename}`}>
                Open
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function SummarySkeleton() {
  return (
    <div role="status" aria-label="Loading summary" style={{ display: 'grid', gap: 32 }}>
      <div className={s.cards}>
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} height={74} />
        ))}
      </div>
      <div style={{ display: 'grid', gap: 10 }}>
        <Skeleton width={140} height={24} />
        {Array.from({ length: 3 }, (_, i) => (
          <Skeleton key={i} height={56} />
        ))}
      </div>
    </div>
  )
}

export function HomePage() {
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const summary = useDashboardSummary()

  const submit = (query: string) => {
    const trimmedQuery = query.trim()
    if (trimmedQuery) navigate(`/search?${new URLSearchParams({ q: trimmedQuery }).toString()}`)
  }

  return (
    <div className={s.page}>
      <header className={s.hero}>
        <h1>
          Welcome to <span className={s.brand}>LifeVault</span>
        </h1>
        <p className={s.lead}>
          Search across your documents, images and notes in natural language. Everything stays on
          this device.
        </p>
      </header>

      <SearchBox
        value={query}
        onChange={setQuery}
        onSubmit={submit}
        onClear={() => setQuery('')}
        label="Search your files"
        placeholder='Ask anything… (e.g., "Find my IELTS score requirement")'
        requireQuery
      />

      {summary.isPending && <SummarySkeleton />}
      {summary.isError && (
        <ErrorState
          error={summary.error}
          title="Could not load your library summary"
          onRetry={() => void summary.refetch()}
        />
      )}
      {summary.data && (
        <>
          <SummaryCards summary={summary.data} />
          <RecentFiles summary={summary.data} />
        </>
      )}
    </div>
  )
}
