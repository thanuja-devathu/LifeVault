import type { ReactNode } from 'react'
import { createContext, useCallback, useContext, useMemo, useRef, useState } from 'react'
import s from '../common/ui.module.css'

type Tone = 'success' | 'error' | 'info'
interface ToastItem {
  id: number
  tone: Tone
  message: string
}
interface ToastApi {
  success: (message: string) => void
  error: (message: string) => void
  info: (message: string) => void
}

const ToastContext = createContext<ToastApi | null>(null)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const nextId = useRef(1)

  const push = useCallback((tone: Tone, message: string) => {
    const id = nextId.current++
    setItems((prev) => [...prev, { id, tone, message }])
    window.setTimeout(
      () => setItems((prev) => prev.filter((toastItem) => toastItem.id !== id)),
      5000,
    )
  }, [])

  const api = useMemo<ToastApi>(
    () => ({
      success: (message) => push('success', message),
      error: (message) => push('error', message),
      info: (message) => push('info', message),
    }),
    [push],
  )

  const toneClass = { success: s.toastSuccess, error: s.toastError, info: s.toastInfo }
  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className={s.toasts} aria-live="polite">
        {items.map((toastItem) => (
          <div
            key={toastItem.id}
            className={`${s.toast} ${toneClass[toastItem.tone]}`}
            role="status"
          >
            {toastItem.message}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast(): ToastApi {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used inside ToastProvider')
  return ctx
}
