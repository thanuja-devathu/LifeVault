import { Button } from '../../components/common/Button'
import s from './files.module.css'

interface BulkActionBarProps {
  count: number
  onMove: () => void
  onDelete: () => void
  onClear: () => void
}

export function BulkActionBar({ count, onMove, onDelete, onClear }: BulkActionBarProps) {
  return (
    <div className={s.bulkBar} role="region" aria-label="Bulk actions">
      <span>{count} selected</span>
      <div className={s.bulkActions}>
        <Button variant="secondary" size="sm" onClick={onMove}>
          Move to collection
        </Button>
        <Button variant="danger" size="sm" onClick={onDelete}>
          Delete
        </Button>
        <Button variant="ghost" size="sm" onClick={onClear}>
          Clear selection
        </Button>
      </div>
    </div>
  )
}
