import { ChevronRight, Gauge, RefreshCcw, Wrench } from 'lucide-react'
import { StatusBadge } from '@/components/common/StatusBadge'
import { Skeleton } from '@/components/ui/skeleton'
import type { StepView, TimelineItem } from '@/lib/agent-run'
import { formatMs } from '@/lib/format'

function StepRow({ step }: { step: StepView }) {
  const args = JSON.stringify(step.input, null, 2)
  const hasArgs = args !== '{}'
  return (
    <li className="rounded-md border bg-background">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 px-3 py-2">
        <span className="tabular w-5 text-xs text-muted-foreground">{step.step}</span>
        <Wrench className="size-3.5 text-muted-foreground" aria-hidden />
        <code className="font-mono text-[13px] font-medium">{step.tool}</code>
        <div className="ml-auto flex items-center gap-1.5">
          {step.rejected && (
            <StatusBadge status="rejected" tone="danger">
              blocked by allowlist
            </StatusBadge>
          )}
          {step.retry > 0 && (
            <StatusBadge status="retry" tone="warning">
              retry ×{step.retry}
            </StatusBadge>
          )}
          {step.status === 'running' ? (
            <>
              <Skeleton className="h-4 w-12" />
              <span className="sr-only">running</span>
            </>
          ) : (
            <>
              <span className="tabular text-xs text-muted-foreground">{formatMs(step.latency_ms)}</span>
              <StatusBadge status={step.status} />
            </>
          )}
        </div>
      </div>
      {(step.summary || step.error) && (
        <p className={`border-t px-3 py-1.5 text-xs ${step.error ? 'text-destructive' : 'text-muted-foreground'}`}>
          {step.error ?? step.summary}
        </p>
      )}
      {hasArgs && (
        <details className="group border-t">
          <summary className="flex cursor-pointer list-none items-center gap-1 rounded-b-md px-3 py-1.5 text-xs text-muted-foreground outline-none select-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 [&::-webkit-details-marker]:hidden">
            <ChevronRight className="size-3 transition-transform duration-150 group-open:rotate-90" aria-hidden />
            Arguments
          </summary>
          <pre className="max-h-64 overflow-auto px-3 pb-2 font-mono text-xs break-words whitespace-pre-wrap text-muted-foreground">{args}</pre>
        </details>
      )}
    </li>
  )
}

export function StepTimeline({ items }: { items: TimelineItem[] }) {
  return (
    <ol className="flex flex-col gap-2" aria-label="Tool steps">
      {items.map((item) =>
        item.kind === 'step' ? (
          <StepRow key={item.key} step={item.step} />
        ) : item.kind === 'limit' ? (
          <li key={item.key} className="flex items-start gap-2 rounded-md border border-dashed px-3 py-2 text-xs">
            <Gauge className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" aria-hidden />
            <span>
              <span className="font-medium">Limit reached.</span> <span className="text-muted-foreground">{item.reason}</span>
            </span>
          </li>
        ) : (
          <li key={item.key} className="flex items-start gap-2 rounded-md border border-dashed border-amber-600/30 bg-amber-500/5 px-3 py-2 text-xs">
            <RefreshCcw className="mt-0.5 size-3.5 shrink-0 text-amber-600 dark:text-amber-400" aria-hidden />
            <span>
              <span className="font-medium">Replanned.</span> <span className="text-muted-foreground">{item.reason}</span>
            </span>
          </li>
        ),
      )}
    </ol>
  )
}
