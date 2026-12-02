import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, renderHook } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { COLLECTION_DATA_KEYS, FILE_DATA_KEYS, useInvalidate } from './invalidation'
import { queryKeys } from './queries'
import { useDebounced } from './useDebounced'
import { useSelection } from './useSelection'

describe('useSelection', () => {
  it('toggles, replaces, removes and clears items', () => {
    const { result } = renderHook(() => useSelection<string>(['a']))
    expect(result.current.isSelected('a')).toBe(true)

    act(() => result.current.toggle('b'))
    expect([...result.current.selected]).toEqual(['a', 'b'])

    act(() => result.current.toggle('a'))
    expect([...result.current.selected]).toEqual(['b'])

    act(() => result.current.replace(['x', 'y', 'z']))
    act(() => result.current.remove(['y']))
    expect([...result.current.selected]).toEqual(['x', 'z'])

    act(() => result.current.clear())
    expect(result.current.selected.size).toBe(0)
  })
})

describe('useDebounced', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('only publishes the latest value after the delay', () => {
    const { result, rerender } = renderHook(({ value }) => useDebounced(value, 300), {
      initialProps: { value: 'a' },
    })
    rerender({ value: 'ab' })
    act(() => vi.advanceTimersByTime(299))
    expect(result.current).toBe('a')
    act(() => vi.advanceTimersByTime(1))
    expect(result.current).toBe('ab')
  })
})

describe('useInvalidate', () => {
  it('invalidates every query root in the list', async () => {
    const client = new QueryClient()
    const spy = vi.spyOn(client, 'invalidateQueries')
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    )
    const { result } = renderHook(() => useInvalidate(COLLECTION_DATA_KEYS), { wrapper })
    await result.current()
    expect(spy.mock.calls.map(([filters]) => filters?.queryKey)).toEqual([
      queryKeys.collections,
      queryKeys.documents,
    ])
  })

  it('file changes also refresh dashboard counters and search results', () => {
    expect(FILE_DATA_KEYS).toEqual([
      queryKeys.documents,
      queryKeys.dashboard,
      queryKeys.collections,
      queryKeys.search,
    ])
  })
})
