import { supabase } from './supabase'
import { ApiError } from './errors'
import { MOCK_FALLBACK, USE_MOCKS, noteFallback } from './mock-mode'
import { getMockSession } from './mock-auth'

export { ApiError } from './errors'

/** The bearer token for the current session (a fake one in mock mode). */
export async function getAccessToken(): Promise<string | null> {
  if (USE_MOCKS) return getMockSession()?.access_token ?? null
  const { data } = await supabase.auth.getSession()
  return data.session?.access_token ?? null
}

async function authedFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const token = await getAccessToken()
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (init.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  return fetch(path, { ...init, headers })
}

/** True when a response means "this route doesn't exist on the API yet" rather than a real error. */
export async function isMissingRoute(res: Response): Promise<boolean> {
  if (!MOCK_FALLBACK) return false
  if (res.status === 501) return true
  const type = res.headers.get('content-type') ?? ''
  // Vite proxy error with the backend down: no JSON body.
  if (res.status >= 500 && !type.includes('json')) return true
  if (res.status !== 404) return false
  const body = await res.clone().json().catch(() => null)
  return body?.detail === 'Not Found'
}

async function mock<T>(path: string, init: RequestInit): Promise<T> {
  const { mockRequest } = await import('@/mocks/handlers')
  const body = typeof init.body === 'string' ? JSON.parse(init.body) : undefined
  return mockRequest(init.method ?? 'GET', path, body) as Promise<T>
}

/** Calls the FastAPI backend (proxied at /api by Vite) with the user's Supabase JWT. */
export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (USE_MOCKS) return mock<T>(path, init)
  let res: Response
  try {
    res = await authedFetch(path, init)
  } catch (err) {
    if (MOCK_FALLBACK) {
      noteFallback(path)
      return mock<T>(path, init)
    }
    throw new ApiError(0, err instanceof Error ? err.message : 'Network error')
  }
  if (!res.ok) {
    if (await isMissingRoute(res)) {
      noteFallback(path)
      return mock<T>(path, init)
    }
    const body = await res.json().catch(() => ({}))
    const detail = typeof body.detail === 'string' ? body.detail : res.statusText
    throw new ApiError(res.status, detail || `Request failed (${res.status})`)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

export { authedFetch }
