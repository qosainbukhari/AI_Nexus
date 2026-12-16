import type { TokenPair } from './types'

/**
 * HTTP client for the AI Nexus API.
 *
 * Token storage:
 * - The access token (15 min) lives only in memory.
 * - The refresh token lives in localStorage so a page reload keeps you
 *   signed in. Trade-off: JavaScript can read it, so the app must never
 *   render untrusted HTML (react-markdown does not, by default).
 *
 * Refresh safety: the backend rotates refresh tokens and treats a reused
 * token as theft, logging out the whole session. So refreshes must never
 * run in parallel - not within a tab (one shared promise) and not across
 * tabs (a Web Lock, re-reading the latest token inside the lock).
 */

const BASE = `${import.meta.env.VITE_API_BASE_URL ?? ''}/api/v1`
const REFRESH_KEY = 'ai_nexus_refresh_token'

export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

let accessToken: string | null = null
let refreshPromise: Promise<boolean> | null = null
let onSessionEnded: (() => void) | null = null

export function setSessionEndedHandler(handler: () => void) {
  onSessionEnded = handler
}

export function hasStoredSession(): boolean {
  return localStorage.getItem(REFRESH_KEY) !== null
}

export function storeTokens(tokens: TokenPair) {
  accessToken = tokens.access_token
  localStorage.setItem(REFRESH_KEY, tokens.refresh_token)
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_KEY)
}

export function clearTokens() {
  accessToken = null
  localStorage.removeItem(REFRESH_KEY)
}

async function parseError(response: Response): Promise<ApiError> {
  try {
    const body = await response.json()
    const error = body?.error
    if (error?.details?.length) {
      const first = error.details[0]
      const field = first.loc?.[first.loc.length - 1]
      return new ApiError(response.status, error.code, field ? `${field}: ${first.msg}` : first.msg)
    }
    return new ApiError(response.status, error?.code ?? 'ERROR', error?.message ?? response.statusText)
  } catch {
    return new ApiError(response.status, 'ERROR', response.statusText || 'Request failed')
  }
}

async function doRefresh(): Promise<boolean> {
  const token = localStorage.getItem(REFRESH_KEY)
  if (!token) return false

  const response = await fetch(`${BASE}/auth/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh_token: token }),
  })

  if (response.ok) {
    storeTokens(await response.json())
    return true
  }

  if (response.status === 401) clearTokens()
  return false
}

/** Refresh the session once, no matter how many callers ask at once. */
export function refreshSession(): Promise<boolean> {
  if (!refreshPromise) {
    const run = navigator.locks
      ? () => navigator.locks.request('ai-nexus-refresh', doRefresh)
      : doRefresh
    refreshPromise = run().finally(() => {
      refreshPromise = null
    })
  }
  return refreshPromise
}

interface RequestOptions {
  method?: string
  body?: unknown
  query?: Record<string, string | number | boolean | undefined | null>
  auth?: boolean
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, query, auth = true } = options

  const url = new URL(`${BASE}${path}`, window.location.origin)
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== '') url.searchParams.set(key, String(value))
  }

  const send = () => {
    const headers: Record<string, string> = {}
    if (body !== undefined) headers['Content-Type'] = 'application/json'
    if (auth && accessToken) headers.Authorization = `Bearer ${accessToken}`
    return fetch(url, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  }

  if (auth && !accessToken && hasStoredSession()) await refreshSession()

  let response = await send()

  // Access token expired or revoked: refresh once and retry.
  if (response.status === 401 && auth && hasStoredSession()) {
    if (await refreshSession()) {
      response = await send()
    }
  }

  if (response.status === 401 && auth) {
    clearTokens()
    onSessionEnded?.()
  }

  if (!response.ok) throw await parseError(response)
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 429) return 'Too many requests. Please wait a moment and try again.'
    return error.message
  }
  if (error instanceof TypeError) return 'Cannot reach the server. Is the API running?'
  return 'Something went wrong.'
}
