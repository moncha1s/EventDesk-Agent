import { ErrorState } from '@/components/common/ErrorState'
import { Section } from '@/components/common/Section'
import { StatTile } from '@/components/common/StatTile'
import { HistoryTimeline } from '@/components/members/HistoryTimeline'
import { ProfileHeader } from '@/components/members/ProfileHeader'
import { Skeleton } from '@/components/ui/skeleton'
import { formatDate } from '@/lib/format'
import { useMyHistory } from '@/lib/queries'

/** Member view: your own check-ins. */
export function MyHistoryPage() {
  const history = useMyHistory()
  const h = history.data
  const last = h?.events.length ? [...h.events].sort((a, b) => b.starts_at.localeCompare(a.starts_at))[0] : null
  const semester = h?.events.filter((e) => new Date(e.starts_at) >= new Date(new Date().getFullYear(), new Date().getMonth() >= 7 ? 7 : 0, 1)).length

  return (
    <div className="mx-auto max-w-3xl">
      {history.isPending ? (
        <div aria-busy="true">
          <Skeleton className="mb-6 h-11 w-64" />
          <Skeleton className="h-48 w-full" />
        </div>
      ) : history.isError ? (
        <ErrorState error={history.error} onRetry={() => history.refetch()} />
      ) : h ? (
        <>
          <ProfileHeader profile={h.profile} />
          <div className="mb-4 grid grid-cols-3 gap-3">
            <StatTile label="Events attended" value={h.events.length} accent={h.events.length > 0} />
            <StatTile label="This semester" value={semester ?? 0} />
            <StatTile label="Last check-in" value={<span className="text-base">{last ? formatDate(last.starts_at) : '—'}</span>} />
          </div>
          <Section title="My check-ins" description="Scan an event’s QR code to add to this list.">
            <HistoryTimeline events={h.events} />
          </Section>
        </>
      ) : null}
    </div>
  )
}
