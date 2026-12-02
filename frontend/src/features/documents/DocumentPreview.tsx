import { ErrorState, SkeletonRows } from '../../components/feedback/feedback'
import { absoluteUrl, fileUrl } from '../../services/api-client'
import type { DocumentOut } from '../../types/api'
import { findTargetBlock } from './locator'
import { ImagePreview } from './previews/ImagePreview'
import { PdfPreview } from './previews/PdfPreview'
import { TablePreview } from './previews/TablePreview'
import { TextPreview } from './previews/TextPreview'
import { ROW_LIMIT } from './useDocumentQueries'
import type { DocumentViewerModel } from './useDocumentViewer'

interface DocumentPreviewProps {
  doc: DocumentOut
  viewer: DocumentViewerModel
}

/** Chooses the preview for the content kind and handles its loading / error states. */
export function DocumentPreview({ doc, viewer }: DocumentPreviewProps) {
  const { contentQuery, content, terms, target } = viewer
  if (contentQuery.isPending) return <SkeletonRows rows={6} height={40} />
  if (contentQuery.isError || !content) {
    return (
      <ErrorState
        error={contentQuery.error}
        title="Could not load the preview"
        onRetry={() => void contentQuery.refetch()}
      />
    )
  }
  const src = absoluteUrl(content.file_url ?? fileUrl(doc.id, 'file'))
  switch (content.preview) {
    case 'pdf':
      return (
        <PdfPreview
          src={src}
          filename={doc.original_filename}
          page={viewer.pdfPage}
          pageCount={doc.page_count}
          zoom={viewer.zoom}
          onPageChange={viewer.setPage}
          onZoomChange={viewer.setZoom}
        />
      )
    case 'image':
      return (
        <ImagePreview
          src={src}
          filename={doc.original_filename}
          blocks={content.blocks}
          terms={terms}
          targetIndex={findTargetBlock(content.blocks, target)}
        />
      )
    case 'table':
      return (
        <TablePreview
          sheets={content.sheets}
          active={viewer.activeSheet}
          row={viewer.params.row}
          terms={terms}
          limit={ROW_LIMIT}
          loading={contentQuery.isPlaceholderData}
          onSelectSheet={viewer.selectSheet}
          onOffsetChange={viewer.setRowOffset}
        />
      )
    case 'text':
      return (
        <TextPreview
          blocks={content.blocks}
          terms={terms}
          targetIndex={findTargetBlock(content.blocks, target)}
        />
      )
  }
}
