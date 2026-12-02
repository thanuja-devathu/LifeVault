import { useId, useRef, useState } from 'react'
import type { FocusEvent, FormEvent, KeyboardEvent } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Button } from '../../components/common/Button'
import { errorMessage } from '../../components/feedback/feedback'
import { useToast } from '../../components/feedback/toast'
import { Icon } from '../../components/layout/Icon'
import { queryKeys } from '../../hooks/queries'
import { searchApi } from '../../services/endpoints'
import s from './search.module.css'

interface SearchBoxProps {
  value: string
  onChange: (value: string) => void
  onSubmit: (query: string) => void
  onClear: () => void
  onAsk?: () => void
  label?: string
  placeholder?: string
  requireQuery?: boolean
}

export function SearchBox({
  value,
  onChange,
  onSubmit,
  onClear,
  onAsk,
  label = 'Search query',
  placeholder = 'Search your files…',
  requireQuery = false,
}: SearchBoxProps) {
  const [focused, setFocused] = useState(false)
  const inputId = useId()
  const inputRef = useRef<HTMLInputElement>(null)
  const queryClient = useQueryClient()
  const toast = useToast()
  const showHistory = focused && value.trim() === ''

  const history = useQuery({
    queryKey: queryKeys.searchHistory,
    queryFn: () => searchApi.history(10),
    enabled: showHistory,
    staleTime: 0,
  })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setFocused(false)
    onSubmit(value)
  }

  const pick = (query: string) => {
    setFocused(false)
    onChange(query)
    onSubmit(query)
  }

  const clearHistory = async () => {
    try {
      await searchApi.clearHistory()
      await queryClient.invalidateQueries({ queryKey: queryKeys.searchHistory })
      toast.success('Search history cleared')
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  const onBlur = (event: FocusEvent<HTMLDivElement>) => {
    if (!event.currentTarget.contains(event.relatedTarget)) setFocused(false)
  }

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === 'Escape') setFocused(false)
  }

  const items = history.data?.items ?? []
  const searchButton = (
    <Button type="submit" size={onAsk ? 'md' : 'sm'} disabled={requireQuery && value.trim() === ''}>
      Search
    </Button>
  )

  return (
    <form
      className={onAsk ? s.searchRow : undefined}
      onSubmit={submit}
      role="search"
      autoComplete="off"
    >
      <div className={s.boxWrap} role="presentation" onBlur={onBlur} onKeyDown={onKeyDown}>
        <div className={s.box}>
          <span className={s.boxIcon}>
            <Icon name="search" size={20} />
          </span>
          <label className="sr-only" htmlFor={inputId}>
            {label}
          </label>
          <input
            id={inputId}
            ref={inputRef}
            className={s.boxInput}
            type="text"
            autoComplete="off"
            value={value}
            placeholder={placeholder}
            onFocus={() => setFocused(true)}
            onChange={(event) => onChange(event.target.value)}
          />
          {value !== '' && (
            <button
              type="button"
              className={s.clearBtn}
              aria-label="Clear search"
              onClick={() => {
                onClear()
                inputRef.current?.focus()
              }}
            >
              ×
            </button>
          )}
          {!onAsk && searchButton}
        </div>
        {showHistory && (
          <div className={s.history} aria-label="Recent searches" role="region">
            <div className={s.historyHead}>
              <span>Recent searches</span>
              {items.length > 0 && (
                <Button variant="ghost" size="sm" onClick={() => void clearHistory()}>
                  Clear history
                </Button>
              )}
            </div>
            {history.isPending && <div className={s.historyEmpty}>Loading…</div>}
            {history.isError && <div className={s.historyEmpty}>Could not load history.</div>}
            {history.isSuccess && items.length === 0 && (
              <div className={s.historyEmpty}>No recent searches.</div>
            )}
            {items.length > 0 && (
              <ul className={s.historyList}>
                {items.map((historyItem) => (
                  <li key={historyItem.id}>
                    <button
                      type="button"
                      className={s.historyItem}
                      onClick={() => pick(historyItem.query)}
                    >
                      <Icon name="search" size={14} />
                      {historyItem.query}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
      {onAsk && (
        <div className={s.searchActions}>
          {searchButton}
          <Button variant="secondary" disabled={value.trim() === ''} onClick={onAsk}>
            Ask question
          </Button>
        </div>
      )}
    </form>
  )
}
