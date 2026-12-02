import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Component } from 'react'
import { healthApi } from '../services/endpoints'
import { queryKeys } from '../hooks/queries'
import { Button } from '../components/common/Button'
import { Spinner } from '../components/feedback/feedback'
import s from '../components/layout/layout.module.css'

/** Shows a retry screen while the backend is unreachable or still starting. */
export function BackendGate({ children }: { children: ReactNode }) {
  const {
    data: health,
    isError,
    refetch,
    isFetching,
  } = useQuery({
    queryKey: queryKeys.health,
    queryFn: healthApi.health,
    retry: false,
    refetchInterval: (query) => (query.state.data?.status === 'ok' ? false : 2000),
  })
  if (health?.status === 'ok') return <>{children}</>
  return (
    <div className={s.gate} role="status">
      <div style={{ textAlign: 'center', display: 'grid', gap: 12, justifyItems: 'center' }}>
        <h1>LifeVault</h1>
        {isError ? (
          <>
            <p className="muted">The local backend is not reachable. It may still be starting.</p>
            <Button onClick={() => void refetch()} loading={isFetching}>
              Retry
            </Button>
          </>
        ) : (
          <>
            <Spinner />
            <p className="muted">Starting up…</p>
          </>
        )}
      </div>
    </div>
  )
}

interface BoundaryState {
  error: Error | null
}

export class ErrorBoundary extends Component<{ children: ReactNode }, BoundaryState> {
  state: BoundaryState = { error: null }

  static getDerivedStateFromError(error: Error): BoundaryState {
    return { error }
  }

  render() {
    if (this.state.error) {
      return (
        <div className={s.gate} role="alert">
          <div style={{ textAlign: 'center', display: 'grid', gap: 12, justifyItems: 'center' }}>
            <h1>Something went wrong</h1>
            <p className="muted">{this.state.error.message}</p>
            <Button onClick={() => window.location.reload()}>Reload</Button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}
