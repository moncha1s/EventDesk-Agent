import { useMemo, useState } from 'react'
import { Bot } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { RecentRuns } from '@/components/agent/RecentRuns'
import { RunPanel } from '@/components/agent/RunPanel'
import { TaskInput } from '@/components/agent/TaskInput'
import type { ProposalLike } from '@/components/approvals/ProposalCard'
import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { PageHeader } from '@/components/common/PageHeader'
import { Section } from '@/components/common/Section'
import { Skeleton } from '@/components/ui/skeleton'
import { runToView } from '@/lib/agent-run'
import { useAgentRun, useProposals } from '@/lib/queries'
import { useAgentStream } from '@/lib/use-agent-stream'

/** A finished run loaded from GET /api/agent/runs/{id}, with its proposals. */
function SavedRun({ id }: { id: string }) {
  const run = useAgentRun(id)
  const proposals = useProposals()
  const view = useMemo(() => (run.data ? runToView(run.data) : null), [run.data])
  if (run.isPending)
    return (
      <div className="flex flex-col gap-4" aria-busy="true">
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-48 w-full" />
      </div>
    )
  if (run.isError) return <ErrorState error={run.error} onRetry={() => run.refetch()} />
  if (!view) return null
  const linked = (proposals.data ?? []).filter((p) => view.proposalIds.includes(p.id))
  return <RunPanel run={view} proposals={linked} />
}

export function AgentPage() {
  const [params, setParams] = useSearchParams()
  const [task, setTask] = useState(() => params.get('task') ?? '')
  const { run, start, stop } = useAgentStream()
  const savedId = run ? null : params.get('run')

  const liveProposals: ProposalLike[] = (run?.proposals ?? []).map((p) => ({
    id: p.proposal_id,
    channel_id: p.channel_id,
    body: p.body,
    payload_sha256: p.payload_sha256,
    status: p.status,
  }))

  function submit() {
    setParams({}, { replace: true })
    void start(task.trim())
  }

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader title="Agent" description="Plans, calls tools, and drafts Slack posts. Nothing is sent until you approve it." />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_17rem]">
        <div className="flex min-w-0 flex-col gap-4">
          <TaskInput value={task} onChange={setTask} onSubmit={submit} onStop={stop} running={run?.phase === 'streaming'} />
          {run ? (
            <RunPanel run={run} proposals={liveProposals} />
          ) : savedId ? (
            <SavedRun id={savedId} />
          ) : (
            <EmptyState
              icon={Bot}
              title="Give the agent a task"
              description="For example: “Close out Alumni Mixer and draft a Slack recap.” You’ll see its plan, every tool call, and the exact message before anything is posted."
            />
          )}
        </div>
        <Section title="Recent runs" className="self-start">
          <RecentRuns limit={10} activeId={savedId ?? run?.runId} />
        </Section>
      </div>
    </div>
  )
}
