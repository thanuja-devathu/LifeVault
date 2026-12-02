import { useEffect, useRef } from 'react'
import { Button } from '../../../components/common/Button'
import { Highlighted } from '../../../components/common/Highlighted'
import { EmptyState } from '../../../components/feedback/feedback'
import type { SheetPreview } from '../../../types/api'
import { pluralize } from '../../../utils/format'
import v from '../viewer.module.css'

interface TablePreviewProps {
  sheets: SheetPreview[]
  active: SheetPreview | null
  row: number | null
  terms: string[]
  limit: number
  loading: boolean
  onSelectSheet: (name: string) => void
  onOffsetChange: (offset: number) => void
}

export function TablePreview({
  sheets,
  active,
  row,
  terms,
  limit,
  loading,
  onSelectSheet,
  onOffsetChange,
}: TablePreviewProps) {
  const rowRef = useRef<HTMLTableRowElement>(null)
  const scrollerRef = useRef<HTMLDivElement>(null)
  const activeKey = `${active?.name ?? ''}:${active?.offset ?? 0}:${row ?? ''}`
  useEffect(() => {
    const target = rowRef.current
    const scroller = scrollerRef.current
    if (!target || !scroller) return
    const bounds = target.getBoundingClientRect()
    scroller.scrollTop +=
      bounds.top -
      scroller.getBoundingClientRect().top +
      (bounds.height - scroller.clientHeight) / 2
  }, [activeKey])

  if (!active) {
    return <EmptyState title="No sheets">This file has no table data to preview.</EmptyState>
  }
  const first = active.rows[0]?.row_number
  const last = active.rows[active.rows.length - 1]?.row_number
  const hasNext = active.offset + active.rows.length < active.total_rows
  return (
    <div className={v.table}>
      {sheets.length > 1 && (
        <div className={v.sheetTabs} role="tablist" aria-label="Sheets">
          {sheets.map((sheet) => (
            <button
              key={sheet.name}
              type="button"
              role="tab"
              aria-selected={sheet.name === active.name}
              className={`${v.sheetTab} ${sheet.name === active.name ? v.sheetTabActive : ''}`}
              onClick={() => onSelectSheet(sheet.name)}
            >
              {sheet.name}
            </button>
          ))}
        </div>
      )}
      <div ref={scrollerRef} className={v.tableScroll}>
        <table className={v.grid} aria-label={`Sheet ${active.name}`}>
          <thead>
            <tr>
              <th scope="col" className={v.rowNum}>
                #
              </th>
              {active.columns.map((col, i) => (
                <th key={i} scope="col">
                  {col}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {active.rows.map((sheetRow) => {
              const isTarget = sheetRow.row_number === row
              return (
                <tr
                  key={sheetRow.row_number}
                  ref={isTarget ? rowRef : undefined}
                  className={isTarget ? v.rowActive : undefined}
                  data-highlighted={isTarget ? 'true' : undefined}
                  aria-current={isTarget ? 'location' : undefined}
                >
                  <th scope="row" className={v.rowNum}>
                    {sheetRow.row_number}
                  </th>
                  {sheetRow.cells.map((cell, i) => (
                    <td key={i}>
                      <Highlighted text={cell} terms={terms} />
                    </td>
                  ))}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <div className={v.tableFooter}>
        <span aria-live="polite">
          {active.rows.length === 0
            ? 'No rows in this sheet'
            : `Rows ${first}–${last} (${pluralize(active.total_rows, 'data row')} total)`}
          {loading && ' · loading…'}
        </span>
        <div className={v.toolbarGroup}>
          <Button
            variant="secondary"
            size="sm"
            disabled={active.offset <= 0 || loading}
            onClick={() => onOffsetChange(Math.max(0, active.offset - limit))}
          >
            Previous rows
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={!hasNext || loading}
            onClick={() => onOffsetChange(active.offset + limit)}
          >
            Next rows
          </Button>
        </div>
      </div>
    </div>
  )
}
