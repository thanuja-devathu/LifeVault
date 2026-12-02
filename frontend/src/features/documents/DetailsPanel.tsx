import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '../../components/common/Button'
import { Badge, StatusBadge } from '../../components/common/FileBadges'
import type { DocumentOut } from '../../types/api'
import { fileTypeLabel, formatBytes, formatDateTime } from '../../utils/format'
import v from './viewer.module.css'

const SUMMARY_LABEL: Record<NonNullable<DocumentOut['summary_source']>, string> = {
  generated: 'Generated summary',
  rule: 'Generated summary (rule-based)',
  user: 'Summary',
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className={v.detailRow}>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

interface DetailsPanelProps {
  doc: DocumentOut
  reindexing: boolean
  onReindex: () => void
}

export function DetailsPanel({ doc, onReindex, reindexing }: DetailsPanelProps) {
  return (
    <div className={v.details}>
      <dl className={v.detailList}>
        <Row label="Type">{fileTypeLabel(doc.extension)}</Row>
        <Row label="Size">{formatBytes(doc.file_size_bytes)}</Row>
        <Row label="Modified">{formatDateTime(doc.modified_at)}</Row>
        <Row label="Uploaded">{formatDateTime(doc.created_at)}</Row>
        <Row label="Indexed">
          {doc.status === 'indexed' ? 'Yes' : 'No'} <StatusBadge status={doc.status} />
          {doc.status === 'indexed' && doc.indexed_at && (
            <span className="muted"> · {formatDateTime(doc.indexed_at)}</span>
          )}
        </Row>
        {doc.page_count != null && <Row label="Pages">{doc.page_count}</Row>}
        {doc.language && <Row label="Language">{doc.language}</Row>}
        {doc.category && <Row label="Category (rule-based)">{doc.category}</Row>}
        {doc.ocr_used && <Row label="OCR">Text was recognised with OCR</Row>}
        {doc.warnings.length > 0 && (
          <Row label="Notes">
            <ul className={v.notes}>
              {doc.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          </Row>
        )}
        <Row label="Collections">
          {doc.collections.length === 0 ? (
            <span className="muted">None</span>
          ) : (
            <span className={v.chips}>
              {doc.collections.map((collection) => (
                <Link
                  key={collection.id}
                  to={`/files?collection=${collection.id}`}
                  className={v.chipLink}
                >
                  <Badge>{collection.name}</Badge>
                </Link>
              ))}
            </span>
          )}
        </Row>
      </dl>

      {doc.status === 'failed' && (
        <div className={v.failure} role="alert">
          <strong>Indexing failed</strong>
          <p>{doc.error_message ?? 'The file could not be indexed.'}</p>
          <Button size="sm" variant="secondary" loading={reindexing} onClick={onReindex}>
            Retry indexing
          </Button>
        </div>
      )}

      <section aria-label="Generated keywords">
        <h3 className={v.sectionTitle}>Keywords (generated, rule-based)</h3>
        {doc.keywords.length === 0 ? (
          <p className="muted">No keywords were generated for this file.</p>
        ) : (
          <div className={v.chips}>
            {doc.keywords.map((keyword) => (
              <Badge key={keyword}>{keyword}</Badge>
            ))}
          </div>
        )}
      </section>

      {doc.summary && (
        <section aria-label="Summary">
          <h3 className={v.sectionTitle}>
            {doc.summary_source ? SUMMARY_LABEL[doc.summary_source] : 'Summary'}
          </h3>
          <p className={v.summary}>{doc.summary}</p>
        </section>
      )}
    </div>
  )
}
