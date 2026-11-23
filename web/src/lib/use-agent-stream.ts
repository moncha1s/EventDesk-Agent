import { useCallback, useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { initialRun, reduceRun, type RunView } from './agent-run'
import { streamAgentRun } from './agent-stream'
import { errorMessage } from './errors'

/** Runs a task through the agent and keeps a live RunView of its SSE stream. */
export function useAgentStream() {
  const qc = useQueryClient()
  const [run, setRun] = useState<RunView | null>(null)
  const abort = useRef<AbortController | null>(null)

  useEffect(() => () => abort.current?.abort(), [])

  const start = useCallback(
    async (task: string) => {
      abort.current?.abort()
      const ctrl = new AbortController()
      abort.current = ctrl
      setRun(initialRun(task))
      try {
        for await (const ev of streamAgentRun(task, ctrl.signal)) {
          if (ctrl.signal.aborted) return
          setRun((r) => (r ? reduceRun(r, ev) : r))
        }
        // A stream that ends without "final" or "error" was cut off.
        setRun((r) => (r && r.phase === 'streaming' ? { ...r, phase: 'error', error: 'The stream ended before the run finished.' } : r))
      } catch (err) {
        if (ctrl.signal.aborted) return
        setRun((r) => (r ? { ...r, phase: 'error', error: errorMessage(err) } : r))
      } finally {
        if (abort.current === ctrl) abort.current = null
        qc.invalidateQueries({ queryKey: ['agent-runs'] })
        qc.invalidateQueries({ queryKey: ['proposals'] })
        qc.invalidateQueries({ queryKey: ['dashboard'] })
      }
    },
    [qc],
  )

  const stop = useCallback(() => {
    abort.current?.abort()
    abort.current = null
    setRun((r) => (r && r.phase === 'streaming' ? { ...r, phase: 'error', error: 'Stopped. The server may still finish this run; check Recent runs.' } : r))
  }, [])

  const clear = useCallback(() => {
    abort.current?.abort()
    setRun(null)
  }, [])

  return { run, start, stop, clear }
}
