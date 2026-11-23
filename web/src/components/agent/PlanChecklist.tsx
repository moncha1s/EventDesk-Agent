import { Check, Circle, CircleDashed, CircleSlash, RefreshCcw, X } from 'lucide-react'
import type { PlanItem } from '@/lib/agent-run'
import { cn } from '@/lib/utils'

function StatusIcon({ status }: { status: string }) {
  const cls = 'size-3.5 shrink-0'
  switch (status) {
    case 'done':
    case 'completed':
      return <Check className={cn(cls, 'text-emerald-600 dark:text-emerald-400')} aria-hidden />
    case 'in_progress':
      return <CircleDashed className={cn(cls, 'text-brand')} aria-hidden />
    case 'failed':
      return <X className={cn(cls, 'text-destructive')} aria-hidden />
    case 'superseded':
    case 'skipped':
      return <CircleSlash className={cn(cls, 'text-muted-foreground/70')} aria-hidden />
    default:
      return <Circle className={cn(cls, 'text-muted-foreground/60')} aria-hidden />
  }
}

const statusText: Record<string, string> = {
  done: 'done',
  completed: 'done',
  in_progress: 'in progress',
  failed: 'failed',
  superseded: 'replaced by a new plan',
  pending: 'to do',
}

/** The plan as a checklist. Each replan starts a new group; replaced steps are struck through. */
export function PlanChecklist({ steps }: { steps: PlanItem[] }) {
  const revisions = [...new Set(steps.map((s) => s.revision))].sort((a, b) => a - b)
  return (
    <div className="flex flex-col gap-3">
      {revisions.map((rev) => {
        const group = steps.filter((s) => s.revision === rev)
        const reason = group.find((s) => s.replan_reason)?.replan_reason
        return (
          <div key={rev}>
            {rev > 0 && (
              <p className="mb-1.5 flex items-start gap-1.5 text-xs text-amber-700 dark:text-amber-400">
                <RefreshCcw className="mt-0.5 size-3 shrink-0" aria-hidden />
                <span>
                  Revised plan{reason ? <>: <span className="text-muted-foreground">{reason}</span></> : null}
                </span>
              </p>
            )}
            <ol className="flex flex-col gap-1.5" aria-label={rev > 0 ? `Plan revision ${rev}` : 'Plan'}>
              {group.map((s) => {
                const muted = s.status === 'done' || s.status === 'completed' || s.status === 'superseded'
                return (
                  <li key={s.key} className="flex items-start gap-2 text-sm">
                    <span className="mt-[3px]">
                      <StatusIcon status={s.status} />
                    </span>
                    <span className={cn(muted && 'text-muted-foreground', s.status === 'superseded' && 'line-through decoration-muted-foreground/50')}>
                      <span className="tabular mr-1.5 text-muted-foreground">{s.id}.</span>
                      {s.description}
                      {s.tool && <code className="ml-1.5 font-mono text-xs text-muted-foreground">{s.tool}</code>}
                      <span className="sr-only"> ({statusText[s.status] ?? s.status})</span>
                    </span>
                  </li>
                )
              })}
            </ol>
          </div>
        )
      })}
    </div>
  )
}
