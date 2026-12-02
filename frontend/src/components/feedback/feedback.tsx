import type { ReactNode } from 'react'
import { ApiError } from '../../services/api-client'
import { Button } from '../common/Button'
import s from '../common/ui.module.css'

export function Skeleton({
  width = '100%',
  height = 16,
}: {
  width?: number | string
  height?: number
}) {
  return <span className={s.skeleton} style={{ width, height }} aria-hidden="true" />
}

export function SkeletonRows({ rows = 4, height = 44 }: { rows?: number; height?: number }) {
  return (
    <div role="status" aria-label="Loading" style={{ display: 'grid', gap: 12 }}>
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} height={height} />
      ))}
    </div>
  )
}

export function Spinner() {
  return <span className={s.spinner} role="status" aria-label="Loading" />
}

export function EmptyState({
  title,
  children,
  action,
}: {
  title: string
  children?: ReactNode
  action?: ReactNode
}) {
  return (
    <div className={s.state}>
      <div className={s.stateTitle}>{title}</div>
      {children && <div>{children}</div>}
      {action}
    </div>
  )
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return 'Something went wrong'
}

export function ErrorState({
  error,
  title = 'Something went wrong',
  onRetry,
}: {
  error: unknown
  title?: string
  onRetry?: () => void
}) {
  return (
    <div className={`${s.state} ${s.stateError}`} role="alert">
      <div className={s.stateTitle}>{title}</div>
      <div>{errorMessage(error)}</div>
      {onRetry && (
        <Button variant="secondary" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  )
}

export function Pagination({
  page,
  pageSize,
  total,
  onChange,
}: {
  page: number
  pageSize: number
  total: number
  onChange: (page: number) => void
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1
  const to = Math.min(total, page * pageSize)
  return (
    <nav className={s.pagination} aria-label="Pagination">
      <span>
        {from}–{to} of {total}
      </span>
      <div className={s.pageButtons}>
        <Button
          variant="secondary"
          size="sm"
          disabled={page <= 1}
          onClick={() => onChange(page - 1)}
        >
          Previous
        </Button>
        <span aria-live="polite" style={{ alignSelf: 'center' }}>
          Page {page} of {pages}
        </span>
        <Button
          variant="secondary"
          size="sm"
          disabled={page >= pages}
          onClick={() => onChange(page + 1)}
        >
          Next
        </Button>
      </div>
    </nav>
  )
}

export function PageHeader({
  title,
  subtitle,
  actions,
  actionsBesideSubtitle = false,
}: {
  title: string
  subtitle?: ReactNode
  actions?: ReactNode
  actionsBesideSubtitle?: boolean
}) {
  const subtitleContent = subtitle && <p className={s.pageSubtitle}>{subtitle}</p>
  const subtitleActions = actionsBesideSubtitle && subtitleContent && actions

  return (
    <div className={s.pageHeader}>
      <div className={subtitleActions ? s.pageHeaderBody : undefined}>
        <h1>{title}</h1>
        {subtitleActions ? (
          <div className={s.pageSubtitleRow}>
            {subtitleContent}
            <div className={s.pageSubtitleAction}>{actions}</div>
          </div>
        ) : (
          subtitleContent
        )}
      </div>
      {!subtitleActions && actions && <div>{actions}</div>}
    </div>
  )
}

export function Notice({ children }: { children: ReactNode }) {
  return (
    <div className={s.banner} role="status">
      {children}
    </div>
  )
}
