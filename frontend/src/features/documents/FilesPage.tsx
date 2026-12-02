import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button } from '../../components/common/Button'
import {
  EmptyState,
  ErrorState,
  PageHeader,
  Pagination,
  SkeletonRows,
} from '../../components/feedback/feedback'
import { useCollections } from '../../hooks/queries'
import type { DocumentOut } from '../../types/api'
import { BulkActionBar } from './BulkActionBar'
import { DeleteFilesDialog } from './DeleteFilesDialog'
import { FilesTable } from './FilesTable'
import { FilesToolbar } from './FilesToolbar'
import { MoveToCollectionDialog } from './MoveToCollectionDialog'
import { RenameFileDialog } from './RenameFileDialog'
import { PAGE_SIZE } from './files-options'
import { useDeleteFiles, useReindexFile } from './useFileMutations'
import { useFilesQuery } from './useFilesQuery'
import { useFilesView } from './useFilesView'
import s from './files.module.css'

type FileDialog =
  | { kind: 'delete'; docs: DocumentOut[] }
  | { kind: 'rename'; doc: DocumentOut }
  | { kind: 'move'; documentIds: string[] }
  | null

export function FilesPage({ pollIntervalMs = 2000 }: { pollIntervalMs?: number }) {
  const navigate = useNavigate()
  const collections = useCollections()
  const view = useFilesView()
  const { selection } = view
  const [dialog, setDialog] = useState<FileDialog>(null)
  const closeDialog = () => setDialog(null)

  const { list, items, total } = useFilesQuery({
    params: view.params,
    page: view.page,
    pollIntervalMs,
    onPageEmptied: view.stepBackToLastPage,
  })
  const remove = useDeleteFiles({
    onDeleted: (docs) => selection.remove(docs.map((doc) => doc.id)),
    onFinished: closeDialog,
  })
  const reindex = useReindexFile()

  const selectedDocs = items.filter((doc) => selection.isSelected(doc.id))

  const content = () => {
    if (list.isPending) {
      return (
        <div className={s.pad}>
          <SkeletonRows rows={6} />
        </div>
      )
    }
    if (list.isError && !list.data) {
      return (
        <ErrorState
          error={list.error}
          title="Could not load your files"
          onRetry={() => void list.refetch()}
        />
      )
    }
    if (items.length > 0) {
      return (
        <FilesTable
          items={items}
          selection={selection}
          reindexing={reindex.isPending}
          onReindex={(doc) => reindex.mutate(doc)}
          onRename={(doc) => setDialog({ kind: 'rename', doc })}
          onMove={(documentIds) => setDialog({ kind: 'move', documentIds })}
          onDelete={(docs) => setDialog({ kind: 'delete', docs })}
        />
      )
    }
    return view.filtersActive ? (
      <EmptyState
        title="No files match your filters"
        action={
          <Button variant="secondary" onClick={view.clearFilters}>
            Clear filters
          </Button>
        }
      >
        Try a different name, type, or collection.
      </EmptyState>
    ) : (
      <EmptyState
        title="No files yet"
        action={<Button onClick={() => navigate('/files/upload')}>Upload Files</Button>}
      >
        Upload documents, images, or spreadsheets to start searching them.
      </EmptyState>
    )
  }

  return (
    <div>
      <PageHeader
        title="My Files"
        subtitle="Everything you have indexed in LifeVault."
        actions={
          <Button onClick={() => navigate('/files/upload')}>
            <span aria-hidden="true">⬆</span> Upload Files
          </Button>
        }
      />

      <FilesToolbar
        search={view.search}
        type={view.type}
        sort={view.sort}
        collectionId={view.collectionId}
        collections={collections.data ?? []}
        onSearchChange={view.changeSearch}
        onTypeChange={view.changeType}
        onSortChange={view.changeSort}
        onCollectionChange={view.changeCollection}
      />

      {selection.selected.size > 0 && (
        <BulkActionBar
          count={selection.selected.size}
          onMove={() => setDialog({ kind: 'move', documentIds: [...selection.selected] })}
          onDelete={() => setDialog({ kind: 'delete', docs: selectedDocs })}
          onClear={selection.clear}
        />
      )}

      <div className={s.tableCard}>
        {content()}
        {items.length > 0 && (
          <div className={s.pad}>
            <Pagination
              page={view.page}
              pageSize={PAGE_SIZE}
              total={total}
              onChange={view.changePage}
            />
          </div>
        )}
      </div>

      {dialog?.kind === 'delete' && (
        <DeleteFilesDialog
          docs={dialog.docs}
          busy={remove.isPending}
          onConfirm={() => remove.mutate(dialog.docs)}
          onCancel={closeDialog}
        />
      )}
      {dialog?.kind === 'rename' && <RenameFileDialog doc={dialog.doc} onClose={closeDialog} />}
      {dialog?.kind === 'move' && (
        <MoveToCollectionDialog
          documentIds={dialog.documentIds}
          onClose={closeDialog}
          onMoved={selection.clear}
        />
      )}
    </div>
  )
}
