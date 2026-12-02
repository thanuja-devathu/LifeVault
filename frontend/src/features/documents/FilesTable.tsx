import type { Selection } from '../../hooks/useSelection'
import type { DocumentOut } from '../../types/api'
import { FileRow } from './FileRow'
import type { FileActionHandlers } from './FileRowActions'
import s from './files.module.css'

interface FilesTableProps extends FileActionHandlers {
  items: DocumentOut[]
  selection: Selection<string>
  reindexing: boolean
}

export function FilesTable({ items, selection, reindexing, ...actions }: FilesTableProps) {
  const allSelected = items.length > 0 && items.every((doc) => selection.isSelected(doc.id))
  return (
    <div className={s.scroll}>
      <table className={s.table}>
        <thead>
          <tr>
            <th className={s.checkCol}>
              <input
                type="checkbox"
                aria-label="Select all files on this page"
                checked={allSelected}
                onChange={() =>
                  allSelected ? selection.clear() : selection.replace(items.map((doc) => doc.id))
                }
              />
            </th>
            <th>Name</th>
            <th>Type</th>
            <th>Uploaded</th>
            <th>Size</th>
            <th>Collections</th>
            <th>Status</th>
            <th className={s.actionsCol}>
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((doc) => (
            <FileRow
              key={doc.id}
              doc={doc}
              selected={selection.isSelected(doc.id)}
              reindexing={reindexing}
              onToggle={() => selection.toggle(doc.id)}
              {...actions}
            />
          ))}
        </tbody>
      </table>
    </div>
  )
}
