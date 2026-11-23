import { AlertTriangle, Sparkles } from 'lucide-react'
import { ProposalCard, type ProposalLike } from '@/components/approvals/ProposalCard'
import { Section } from '@/components/common/Section'
import { StatusBadge } from '@/components/common/StatusBadge'
import { Skeleton } from '@/components/ui/skeleton'
import type { RunView } from '@/lib/agent-run'
import { formatMs, formatTokens } from '@/lib/format'
import { PlanChecklist } from './PlanChecklist'
import { StepTimeline } from './StepTimeline'
import { TraceLink } from './TraceLink'

function liveStatus(run: RunView) {
  if (run.phase === 'error') return `Run stopped: ${run.error}`
  if (run.final?.status === 'needs_clarification') return 'The agent needs more information'
  if (run.final) return `Run ${run.final.status.replace('_', ' ')} in ${formatMs(run.final.latency_ms)}`
  if (!run.plan.length) return run.runId ? 'Planning…' : 'Starting…'
  const last = [...run.timeline].reverse().find((t) => t.kind === 'step')
  if (last?.kind === 'step' && last.step.status === 'running') return `Running ${last.step.tool}…`
  if (run.proposals.length) return 'Drafted a Slack post; finishing up…'
  return 'Working…'
}

export function RunPanel({ run, proposals }: { run: RunView; proposals: ProposalLike[] }) {
  const streaming = run.phase === 'streaming'
  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-lg border bg-card px-4 py-3">
        <p className="text-xs text-muted-foreground">Task</p>
        <p className="mt-0.5 text-sm font-medium">{run.task}</p>
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          {run.final ? <StatusBadge status={run.final.status} /> : run.phase === 'error' ? <StatusBadge status="failed" /> : <StatusBadge status="running" />}
          {run.taskType && <span className="rounded-md bg-muted px-1.5 py-0.5 font-mono">{run.taskType}</span>}
          <span role="status" aria-live="polite" className="min-w-0">
            {liveStatus(run)}
          </span>
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <Section title="Plan" description={streaming ? 'Updates as steps finish' : undefined}>
          {run.plan.length ? (
            <PlanChecklist steps={run.plan} />
          ) : streaming ? (
            <div className="flex flex-col gap-2" aria-hidden>
              <Skeleton className="h-4 w-3/4" />
              <Skeleton className="h-4 w-2/3" />
              <Skeleton className="h-4 w-1/2" />
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">No plan recorded.</p>
          )}
        </Section>
        <Section title="Steps" description={run.timeline.length ? `${run.timeline.filter((t) => t.kind === 'step').length} tool calls` : undefined}>
          {run.timeline.length ? (
            <StepTimeline items={run.timeline} />
          ) : streaming ? (
            <Skeleton className="h-10 w-full" />
          ) : (
            <p className="text-sm text-muted-foreground">No tools were called.</p>
          )}
        </Section>
      </div>

      {proposals.map((p) => (
        <ProposalCard key={p.id} proposal={p} />
      ))}

      {run.error && (
        <div role="alert" className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden />
          <p>{run.error}</p>
        </div>
      )}

      {run.final && (
        <Section
          title={
            <span className="inline-flex items-center gap-1.5">
              <Sparkles className="size-3.5 text-brand" aria-hidden /> Answer
            </span>
          }
          actions={run.final.langfuse_trace_id ? <TraceLink traceId={run.final.langfuse_trace_id} /> : null}
        >
          <p className="text-sm leading-relaxed whitespace-pre-wrap">{run.final.output || <span className="text-muted-foreground">No output.</span>}</p>
          {run.final.clarification_question && run.final.clarification_question !== run.final.output && (
            <p className="mt-3 rounded-md border border-amber-600/30 bg-amber-500/5 px-3 py-2 text-sm">
              <span className="font-medium">Question: </span>
              {run.final.clarification_question}
            </p>
          )}
          <dl className="tabular mt-3 flex flex-wrap gap-x-4 gap-y-1 border-t pt-2 text-xs text-muted-foreground">
            <div className="flex gap-1">
              <dt>Latency</dt>
              <dd className="text-foreground">{formatMs(run.final.latency_ms)}</dd>
            </div>
            <div className="flex gap-1">
              <dt>Input tokens</dt>
              <dd className="text-foreground">{formatTokens(run.final.input_tokens)}</dd>
            </div>
            <div className="flex gap-1">
              <dt>Output tokens</dt>
              <dd className="text-foreground">{formatTokens(run.final.output_tokens)}</dd>
            </div>
          </dl>
        </Section>
      )}
    </div>
  )
}
