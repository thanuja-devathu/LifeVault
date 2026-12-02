import { useCallback, useState } from 'react'

export interface Selection<T> {
  selected: ReadonlySet<T>
  isSelected: (entry: T) => boolean
  toggle: (entry: T) => void
  replace: (items: Iterable<T>) => void
  remove: (items: Iterable<T>) => void
  clear: () => void
}

/** Immutable multi-select state backed by a Set. */
export function useSelection<T>(initial: Iterable<T> = []): Selection<T> {
  const [selected, setSelected] = useState<ReadonlySet<T>>(() => new Set(initial))

  const toggle = useCallback((entry: T) => {
    setSelected((prev) => {
      const next = new Set(prev)
      if (next.has(entry)) next.delete(entry)
      else next.add(entry)
      return next
    })
  }, [])
  const replace = useCallback((items: Iterable<T>) => setSelected(new Set(items)), [])
  const remove = useCallback((items: Iterable<T>) => {
    const gone = new Set(items)
    setSelected((prev) => new Set([...prev].filter((entry) => !gone.has(entry))))
  }, [])
  const clear = useCallback(() => setSelected(new Set()), [])
  const isSelected = useCallback((entry: T) => selected.has(entry), [selected])

  return { selected, isSelected, toggle, replace, remove, clear }
}
