import { useMutation, useQuery } from '@tanstack/react-query'
import { useCallback, useEffect, useReducer, useRef } from 'react'
import { useToast } from '../../components/feedback/toast'
import { errorMessage } from '../../components/feedback/feedback'
import { FILE_DATA_KEYS, useInvalidate } from '../../hooks/invalidation'
import { queryKeys } from '../../hooks/queries'
import { documentsApi, jobsApi } from '../../services/endpoints'
import { validateFile } from '../../utils/files'
import { uploadReducer, initialUploadState } from './upload-reducer'
import {
  isBusy,
  matchResults,
  pollingDocumentIds,
  pollingJobIds,
  uploadableIds,
} from './upload-selectors'
import type { UploadEntry } from './upload-types'

interface UploaderOptions {
  maxMb: number
  autoIndex: boolean
  collectionId: string
  pollIntervalMs: number
}

export function useUploader({ maxMb, autoIndex, collectionId, pollIntervalMs }: UploaderOptions) {
  const [state, dispatch] = useReducer(uploadReducer, initialUploadState)
  const toast = useToast()
  const nextId = useRef(1)
  const refreshFiles = useInvalidate(FILE_DATA_KEYS)
  const invalidate = useCallback(() => void refreshFiles(), [refreshFiles])

  const addFiles = useCallback(
    (files: File[]) => {
      dispatch({
        type: 'add',
        candidates: files.map((file) => ({
          id: `f${nextId.current++}`,
          file,
          check: validateFile(file, maxMb),
        })),
      })
    },
    [maxMb],
  )

  const upload = useCallback(
    async (entries: UploadEntry[], policy: 'skip' | 'replace') => {
      if (entries.length === 0) return
      const sent = entries.map((entry) => ({ id: entry.id, file: entry.file }))
      dispatch({ type: 'uploadStarted', ids: sent.map((entry) => entry.id) })
      try {
        const response = await documentsApi.upload(
          sent.map((entry) => entry.file),
          { duplicate_policy: policy, collection_id: collectionId || undefined },
        )
        dispatch({ type: 'uploadResults', results: matchResults(sent, response.items) })
        invalidate()
      } catch (error) {
        const message = errorMessage(error)
        dispatch({ type: 'uploadFailed', ids: sent.map((entry) => entry.id), message })
        toast.error(`Upload failed: ${message}`)
      }
    },
    [collectionId, invalidate, toast],
  )

  const uploadAll = useCallback(() => {
    const ids = new Set(uploadableIds(state))
    return upload(
      state.entries.filter((entry) => ids.has(entry.id)),
      'skip',
    )
  }, [state, upload])

  const replace = useCallback(
    (id: string) => {
      const entry = state.entries.find((candidateEntry) => candidateEntry.id === id)
      return entry ? upload([entry], 'replace') : Promise.resolve()
    },
    [state.entries, upload],
  )

  const retry = useMutation({
    mutationFn: (entry: UploadEntry) => {
      if (!entry.documentId) throw new Error('This file has no indexed document to retry')
      return documentsApi.reindex(entry.documentId)
    },
    onMutate: (entry) => dispatch({ type: 'retryStarted', id: entry.id }),
    onError: (error, entry) => {
      dispatch({ type: 'retryFailed', id: entry.id, message: errorMessage(error) })
      toast.error(`Could not retry ${entry.file.name}: ${errorMessage(error)}`)
    },
    onSettled: invalidate,
  })

  const documentIds = pollingDocumentIds(state, autoIndex)
  const jobIds = pollingJobIds(state, autoIndex)
  const uploading = state.entries.some((entry) => entry.phase === 'uploading')
  const polling = useQuery({
    queryKey: queryKeys.uploadStatus(documentIds, jobIds),
    enabled: documentIds.length > 0 && !uploading,
    refetchInterval: pollIntervalMs,
    gcTime: 0,
    queryFn: async () => {
      const page = await documentsApi.list({ ids: documentIds.slice(0, 100), page_size: 100 })
      let jobs: Awaited<ReturnType<typeof jobsApi.list>>['items'] = []
      if (jobIds.length > 0) {
        try {
          jobs = (await jobsApi.list(jobIds.slice(0, 100), 100)).items
        } catch {
          // progress is optional; the stage from the document list is authoritative
        }
      }
      return { documents: page.items, jobs }
    },
  })

  const { data: pollData, dataUpdatedAt } = polling
  useEffect(() => {
    if (pollData) {
      dispatch({ type: 'statusUpdate', documents: pollData.documents, jobs: pollData.jobs })
    }
  }, [pollData, dataUpdatedAt])

  const busy = isBusy(state, autoIndex)
  const wasBusy = useRef(false)
  useEffect(() => {
    if (wasBusy.current && !busy) invalidate()
    wasBusy.current = busy
  }, [busy, invalidate])

  return {
    state,
    dispatch,
    addFiles,
    uploadAll,
    replace,
    retry: (entry: UploadEntry) => retry.mutate(entry),
    busy,
    pollError: polling.isError ? errorMessage(polling.error) : null,
  }
}
