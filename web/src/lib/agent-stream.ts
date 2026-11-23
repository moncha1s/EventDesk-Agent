import { authedFetch, isMissingRoute } from './api'
import { ApiError } from './errors'
import { MOCK_FALLBACK, USE_MOCKS, noteFallback } from './mock-mode'
import type { AgentStreamEvent } from './types'

/** Parses an SSE body into JSON events. Handles chunks split mid-line and multi-line data fields. */
export async function* parseSse(body: ReadableStream<Uint8Array>): AsyncGenerator<AgentStreamEvent> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n?/g, '\n')
      let sep: number
      while ((sep = buffer.indexOf('\n\n')) !== -1) {
        const block = buffer.slice(0, sep)
        buffer = buffer.slice(sep + 2)
        const event = parseBlock(block)
        if (event) yield event
      }
    }
    const tail = parseBlock(buffer)
    if (tail) yield tail
  } finally {
    reader.releaseLock()
  }
}

function parseBlock(block: string): AgentStreamEvent | null {
  const data = block
    .split('\n')
    .filter((l) => l.startsWith('data:'))
    .map((l) => l.slice(5).replace(/^ /, ''))
    .join('\n')
  if (!data) return null
  try {
    return JSON.parse(data) as AgentStreamEvent
  } catch {
    console.warn('Ignoring malformed SSE data', data)
    return null
  }
}

async function* mockStream(task: string, signal?: AbortSignal) {
  const { mockAgentStream } = await import('@/mocks/agent')
  yield* mockAgentStream(task, signal)
}

/**
 * Starts an agent run (POST /api/agent/runs) and yields its SSE events.
 * Uses fetch + ReadableStream because EventSource can't POST or send a Bearer token.
 */
export async function* streamAgentRun(task: string, signal?: AbortSignal): AsyncGenerator<AgentStreamEvent> {
  if (USE_MOCKS) {
    yield* mockStream(task, signal)
    return
  }
  let res: Response
  try {
    res = await authedFetch('/api/agent/runs', {
      method: 'POST',
      body: JSON.stringify({ task }),
      headers: { Accept: 'text/event-stream' },
      signal,
    })
  } catch (err) {
    if (signal?.aborted) throw err
    if (MOCK_FALLBACK) {
      noteFallback('/api/agent/runs')
      yield* mockStream(task, signal)
      return
    }
    throw new ApiError(0, 'Could not reach the API')
  }
  if (!res.ok) {
    if (await isMissingRoute(res)) {
      noteFallback('/api/agent/runs')
      yield* mockStream(task, signal)
      return
    }
    const body = await res.json().catch(() => ({}))
    throw new ApiError(res.status, typeof body.detail === 'string' ? body.detail : `The agent could not start (${res.status})`)
  }
  if (!res.body) throw new ApiError(500, 'The agent returned an empty response')
  yield* parseSse(res.body)
}
