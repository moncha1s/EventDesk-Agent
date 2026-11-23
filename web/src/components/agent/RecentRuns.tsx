import { Bot } from 'lucide-react'
import { Link } from 'react-router-dom'
import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { StatusBadge } from '@/components/common/StatusBadge'
import { Skeleton } from '@/components/ui/skeleton'
import { formatMs, formatRelative } from '@/lib/format'
import { useAgentRuns } from '@/lib/queries'
import { cn } from '@/lib/utils'

/** Recent agent runs; each links to the console with that run loaded. */
export function RecentRuns({ limit = 5, activeId }: { limit?: number; activeId?: string }) {
  const runs = useAgentRuns(limit)

  if (runs.isPending)
    return (
      <div className="flex flex-col gap-3" aria-hidden>
        {Array.from({ length: 3 }, (_, i) => (
          <div key={i} className="space-y-1.5">
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-3 w-1/3" />
          </div>
        ))}
      </div>
    )
  if (runs.isError) return <ErrorState error={runs.error} onRetry={() => runs.refetch()} />
  if (!runs.data.length)
    return <EmptyState icon={Bot} title="No agent runs yet" description="Ask the agent to close out an event." className="py-8" />

  return (
    <ul className="-mx-2 flex flex-col">
      {runs.data.map((r) => (
        <li key={r.id}>
          <Link
            to={`/agent?run=${r.id}`}
            aria-current={r.id === activeId ? 'true' : undefined}
            className={cn(
              'block rounded-md px-2 py-2 transition-colors duration-150 outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring/50',
              r.id === activeId && 'bg-muted',
            )}
          >
            <p className="line-clamp-2 text-sm">{r.task}</p>
            <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              <StatusBadge status={r.status} />
              <span className="tabular">{formatRelative(r.created_at)}</span>
              {r.latency_ms != null && <span className="tabular">· {formatMs(r.latency_ms)}</span>}
            </div>
          </Link>
        </li>
      ))}
    </ul>
  )
}
