import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import type { DocumentMatch } from '../../types/api'
import {
  locatorToParams,
  pickActiveSheet,
  queryTerms,
  readViewerParams,
  resolvePdfPage,
  resolveTarget,
} from './locator'
import { useDocumentContent, useDocumentDetail, useDocumentMatches } from './useDocumentQueries'

const POSITION_PARAMS = ['page', 'sheet', 'row', 'para', 'line', 'chunk']

/** All data and URL-driven state of the document viewer; components only render it. */
export function useDocumentViewer(id: string, pollIntervalMs: number) {
  const [searchParams, setSearchParams] = useSearchParams()
  const params = readViewerParams(searchParams)
  const [zoom, setZoom] = useState(100)
  const [rowWindow, setRowWindow] = useState<{ key: string; offset: number } | null>(null)

  const docQuery = useDocumentDetail(id, pollIntervalMs)
  const doc = docQuery.data

  // A row window only applies to the sheet/row it was chosen for.
  const urlKey = `${params.sheet ?? ''}|${params.row ?? ''}`
  const offset = rowWindow?.key === urlKey ? rowWindow.offset : null
  const contentQuery = useDocumentContent({
    id,
    doc,
    sheet: params.sheet,
    row: params.row,
    offset,
  })
  const content = contentQuery.data
  const matchesQuery = useDocumentMatches(id, params.q)

  const updateParams = (change: (next: URLSearchParams) => void) => {
    const next = new URLSearchParams(searchParams)
    change(next)
    setSearchParams(next, { replace: true })
  }

  const chunkSource = params.chunk
    ? matchesQuery.data?.items.find((documentMatch) => documentMatch.chunk_id === params.chunk)
        ?.source
    : undefined

  return {
    params,
    docQuery,
    doc,
    contentQuery,
    content,
    terms: queryTerms(params.q),
    target: resolveTarget(params, chunkSource),
    pdfPage: resolvePdfPage(params, chunkSource, doc?.page_count ?? null),
    activeSheet:
      content?.preview === 'table' ? pickActiveSheet(content.sheets, params.sheet) : null,
    zoom,
    setZoom,
    setPage: (page: number) => updateParams((next) => next.set('page', String(page))),
    selectSheet: (name: string) => {
      setRowWindow(null)
      updateParams((next) => {
        next.set('sheet', name)
        next.delete('row')
      })
    },
    setRowOffset: (nextOffset: number) => setRowWindow({ key: urlKey, offset: nextOffset }),
    searchWithinFile: (query: string) =>
      updateParams((next) => {
        if (query) next.set('q', query)
        else next.delete('q')
        next.delete('chunk')
      }),
    selectMatch: (match: DocumentMatch) => {
      setRowWindow(null)
      updateParams((next) => {
        for (const key of POSITION_PARAMS) next.delete(key)
        locatorToParams(match.source).forEach((value, key) => next.set(key, value))
        next.set('chunk', match.chunk_id)
      })
    },
  }
}

export type DocumentViewerModel = ReturnType<typeof useDocumentViewer>
