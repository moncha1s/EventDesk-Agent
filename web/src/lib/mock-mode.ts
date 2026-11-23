import { useSyncExternalStore } from 'react'

/** VITE_USE_MOCKS=true serves every request (and auth) from web/src/mocks. */
export const USE_MOCKS = import.meta.env.VITE_USE_MOCKS === 'true'

/**
 * In dev, a route the backend hasn't built yet (FastAPI's bare 404 "Not Found", 501, or the
 * Vite proxy failing because the API is down) falls back to fixtures so screens stay demoable.
 * Production builds never fake data. Set VITE_MOCK_FALLBACK=false to disable.
 */
export const MOCK_FALLBACK = import.meta.env.DEV && import.meta.env.VITE_MOCK_FALLBACK !== 'false'

const fellBack = new Set<string>()
const listeners = new Set<() => void>()
let snapshot = 0

export function noteFallback(path: string) {
  const key = path.split('?')[0]
  if (fellBack.has(key)) return
  fellBack.add(key)
  console.info(`[mocks] ${key} is not available on the API yet; serving fixtures.`)
  snapshot++
  listeners.forEach((l) => l())
}

/** Number of routes currently served from fixtures in fallback mode (0 = all real). */
export function useFallbackCount() {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb)
      return () => listeners.delete(cb)
    },
    () => (snapshot ? fellBack.size : 0),
  )
}
