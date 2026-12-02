import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { EmptyState, ErrorState, SkeletonRows } from '../../components/feedback/feedback'
import { ApiError } from '../../services/api-client'
import { DocumentPreview } from './DocumentPreview'
import { useDocumentViewer } from './useDocumentViewer'
import { ViewerHeader } from './ViewerHeader'
import { ViewerSidePanel } from './ViewerSidePanel'
import v from './viewer.module.css'

export function DocumentViewerPage({ pollIntervalMs = 2000 }: { pollIntervalMs?: number }) {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  const viewer = useDocumentViewer(id, pollIntervalMs)
  const { docQuery, doc } = viewer

  const goBack = () => {
    if (location.key !== 'default') navigate(-1)
    else navigate('/files')
  }

  if (docQuery.isPending) {
    return (
      <div className={v.page}>
        <SkeletonRows rows={5} height={56} />
      </div>
    )
  }
  if (docQuery.isError || !doc) {
    const notFound = docQuery.error instanceof ApiError && docQuery.error.status === 404
    return (
      <div className={v.page}>
        <div className={v.back}>
          <Link to="/files">← Back to My Files</Link>
        </div>
        {notFound ? (
          <EmptyState title="File not found">This file does not exist or was deleted.</EmptyState>
        ) : (
          <ErrorState
            error={docQuery.error}
            title="Could not load this file"
            onRetry={() => void docQuery.refetch()}
          />
        )}
      </div>
    )
  }

  return (
    <div className={v.page}>
      <ViewerHeader doc={doc} onBack={goBack} />
      <div className={v.layout}>
        <section className={v.preview} aria-label="Preview">
          <DocumentPreview doc={doc} viewer={viewer} />
        </section>
        <ViewerSidePanel doc={doc} viewer={viewer} />
      </div>
    </div>
  )
}
