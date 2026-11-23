import { Inbox } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { ProposalCard } from '@/components/approvals/ProposalCard'
import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { PageHeader } from '@/components/common/PageHeader'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useProposals } from '@/lib/queries'
import type { ProposalStatus } from '@/lib/types'

const TABS: { value: ProposalStatus; label: string; empty: string }[] = [
  { value: 'pending', label: 'Pending', empty: 'Nothing waiting for approval. Drafts from the agent land here.' },
  { value: 'sent', label: 'Sent', empty: 'Approved posts that reached Slack show up here.' },
  { value: 'failed', label: 'Failed', empty: 'No failed deliveries.' },
  { value: 'unknown', label: 'Unknown', empty: 'No unconfirmed deliveries. These appear when Slack times out after a send.' },
]

function ProposalList({ status, empty }: { status: ProposalStatus; empty: string }) {
  const list = useProposals(status)
  if (list.isPending)
    return (
      <div className="flex flex-col gap-3" aria-busy="true">
        <Skeleton className="h-36 w-full" />
        <Skeleton className="h-36 w-full" />
      </div>
    )
  if (list.isError) return <ErrorState error={list.error} onRetry={() => list.refetch()} />
  if (!list.data.length) return <EmptyState icon={Inbox} title={`No ${status} proposals`} description={empty} />
  return (
    <div className="flex flex-col gap-3">
      {list.data.map((p) => (
        // Keyed on status too, so a card re-mounts with fresh data after it moves tabs.
        <ProposalCard key={`${p.id}-${p.status}`} proposal={p} />
      ))}
    </div>
  )
}

export function ApprovalsPage() {
  const [params, setParams] = useSearchParams()
  const tab = (TABS.find((t) => t.value === params.get('tab'))?.value ?? 'pending') as ProposalStatus
  const pending = useProposals('pending')

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="Approvals" description="Every Slack post the agent drafts waits here until an officer approves the exact text." />
      <Tabs value={tab} onValueChange={(v) => setParams(v === 'pending' ? {} : { tab: String(v) }, { replace: true })}>
        <TabsList className="mb-3">
          {TABS.map((t) => (
            <TabsTrigger key={t.value} value={t.value} className="px-3">
              {t.label}
              {t.value === 'pending' && !!pending.data?.length && (
                <span className="tabular ml-1 rounded-sm bg-brand/20 px-1 text-xs">{pending.data.length}</span>
              )}
            </TabsTrigger>
          ))}
        </TabsList>
        {TABS.map((t) => (
          <TabsContent key={t.value} value={t.value}>
            {tab === t.value && <ProposalList status={t.value} empty={t.empty} />}
          </TabsContent>
        ))}
      </Tabs>
    </div>
  )
}
