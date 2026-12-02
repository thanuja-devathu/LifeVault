import type { ReactNode } from 'react'
import { useEffect, useRef, useState } from 'react'
import s from './ui.module.css'

export interface MenuItemDef {
  label: string
  onSelect: () => void
  danger?: boolean
  disabled?: boolean
}

export function Menu({
  label,
  items,
  trigger,
}: {
  label: string
  items: MenuItemDef[]
  trigger?: ReactNode
}) {
  const [open, setOpen] = useState(false)
  const wrapRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDown = (event: MouseEvent) => {
      if (!wrapRef.current?.contains(event.target as Node)) setOpen(false)
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  return (
    <div className={s.menuWrap} ref={wrapRef}>
      <button
        type="button"
        className={`${s.btn} ${s.ghost} ${s.icon}`}
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((wasOpen) => !wasOpen)}
      >
        {trigger ?? '⋯'}
      </button>
      {open && (
        <div className={s.menu} role="menu">
          {items.map((menuItemDef) => (
            <button
              key={menuItemDef.label}
              type="button"
              role="menuitem"
              disabled={menuItemDef.disabled}
              className={`${s.menuItem} ${menuItemDef.danger ? s.menuDanger : ''}`}
              onClick={() => {
                setOpen(false)
                menuItemDef.onSelect()
              }}
            >
              {menuItemDef.label}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
