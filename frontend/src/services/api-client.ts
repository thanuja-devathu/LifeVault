import type { ApiErrorBody } from '../types/api'

// Same-origin by default: the Vite dev server proxies /api to the local backend.
const DEFAULT_BASE = '/api/v1'

const API_BASE: string = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? DEFAULT_BASE

/** Origin of the API (used to turn relative file URLs like /api/v1/documents/x/file into absolute ones). */
const API_ORIGIN: string = (() => {
  try {
    return new URL(API_BASE).origin
  } catch {
    return ''
  }
})()

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly requestId: string | null
  readonly details: unknown

  constructor(status: number, body: Partial<ApiErrorBody>) {
    super(body.message ?? `Request failed (${status})`)
    this.name = 'ApiError'
    this.status = status
    this.code = body.code ?? 'HTTP_ERROR'
    this.requestId = body.request_id ?? null
    this.details = body.details ?? null
  }
}

export function absoluteUrl(path: string): string {
  return /^https?:\/\//.test(path) ? path : `${API_ORIGIN}${path}`
}

export function fileUrl(documentId: string, kind: 'file' | 'download'): string {
  return `${API_BASE}/documents/${documentId}/${kind}`
}

type Query = Record<string, string | number | boolean | null | undefined>

export function buildQuery(params?: Query): string {
  if (!params) return ''
  const usp = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue
    usp.set(key, String(value))
  }
  const queryString = usp.toString()
  return queryString ? `?${queryString}` : ''
}

async function parseError(response: Response): Promise<ApiError> {
  let body: Partial<ApiErrorBody> = {}
  try {
    const json = (await response.json()) as { error?: Partial<ApiErrorBody> }
    body = json.error ?? {}
  } catch {
    // non-JSON error body
  }
  return new ApiError(response.status, body)
}

interface RequestOptions {
  method?: string
  query?: Query
  json?: unknown
  body?: FormData
  signal?: AbortSignal
}

async function requestResponse(path: string, options: RequestOptions = {}): Promise<Response> {
  const headers: Record<string, string> = {}
  let body: BodyInit | undefined
  if (options.json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(options.json)
  } else if (options.body) {
    body = options.body
  }
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}${buildQuery(options.query)}`, {
      method: options.method ?? 'GET',
      headers,
      body,
      signal: options.signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, {
      code: 'NETWORK_ERROR',
      message: 'Cannot reach the LifeVault backend. Is it running?',
    })
  }
  if (!response.ok) throw await parseError(response)
  return response
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await requestResponse(path, options)
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

export const api = {
  download: (path: string) => requestResponse(path),
  get: <T>(path: string, query?: Query, signal?: AbortSignal) =>
    request<T>(path, { query, signal }),
  post: <T>(path: string, json?: unknown, query?: Query) =>
    request<T>(path, { method: 'POST', json, query }),
  put: <T>(path: string, json: unknown) => request<T>(path, { method: 'PUT', json }),
  patch: <T>(path: string, json: unknown) => request<T>(path, { method: 'PATCH', json }),
  delete: <T = void>(path: string) => request<T>(path, { method: 'DELETE' }),
  upload: <T>(path: string, form: FormData, query?: Query) =>
    request<T>(path, { method: 'POST', body: form, query }),
}
