import { Button } from '../../../components/common/Button'
import v from '../viewer.module.css'

const ZOOM_LEVELS = [50, 75, 100, 125, 150, 200, 300]

interface PdfPreviewProps {
  src: string
  filename: string
  page: number
  pageCount: number | null
  zoom: number
  onPageChange: (page: number) => void
  onZoomChange: (zoom: number) => void
}

export function PdfPreview({
  src,
  filename,
  page,
  pageCount,
  zoom,
  onPageChange,
  onZoomChange,
}: PdfPreviewProps) {
  const lastPage = pageCount ?? Number.POSITIVE_INFINITY
  const zoomIndex = Math.max(0, ZOOM_LEVELS.indexOf(zoom))
  return (
    <div className={v.pdf}>
      <div className={v.pdfToolbar} role="toolbar" aria-label="PDF controls">
        <div className={v.toolbarGroup}>
          <Button
            variant="secondary"
            size="icon"
            aria-label="Previous page"
            disabled={page <= 1}
            onClick={() => onPageChange(page - 1)}
          >
            ←
          </Button>
          <span aria-live="polite">
            Page {page}
            {pageCount ? ` of ${pageCount}` : ''}
          </span>
          <Button
            variant="secondary"
            size="icon"
            aria-label="Next page"
            disabled={page >= lastPage}
            onClick={() => onPageChange(page + 1)}
          >
            →
          </Button>
        </div>
        <div className={v.toolbarGroup}>
          <Button
            variant="secondary"
            size="icon"
            aria-label="Zoom out"
            disabled={zoomIndex <= 0}
            onClick={() => onZoomChange(ZOOM_LEVELS[zoomIndex - 1] ?? zoom)}
          >
            −
          </Button>
          <span aria-live="polite">{zoom}%</span>
          <Button
            variant="secondary"
            size="icon"
            aria-label="Zoom in"
            disabled={zoomIndex >= ZOOM_LEVELS.length - 1}
            onClick={() => onZoomChange(ZOOM_LEVELS[zoomIndex + 1] ?? zoom)}
          >
            +
          </Button>
        </div>
      </div>
      <iframe
        key={`${page}-${zoom}`}
        className={v.pdfFrame}
        title={`PDF preview of ${filename}`}
        src={`${src}#page=${page}&zoom=${zoom}`}
      />
      <p className={v.pdfNote}>
        Page and zoom are applied through your browser&apos;s built-in PDF viewer.
      </p>
    </div>
  )
}
