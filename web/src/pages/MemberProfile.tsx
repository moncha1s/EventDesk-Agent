import { ArrowLeft } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { ErrorState } from '@/components/common/ErrorState'
import { Section } from '@/components/common/Section'
import { StatTile } from '@/components/common/StatTile'
import { HistoryTimeline } from '@/components/members/HistoryTimeline'
import { ProfileHeader } from '@/components/members/ProfileHeader'
import { Skeleton } from '@/components/ui/skeleton'
import { formatDate, formatPercent } from '@/lib/format'
import { useEvents, useMemberHistory } from '@/lib/queries'
import type { Event, HistoryEntry } from '@/lib/types'

/** Consecutive most-recent past events attended. */
function streak(history: HistoryEntry[], events: Event[]) {
  const attended = new Set(history.map((h) => h.event_id))
  const past = events.filter((e) => e.status !== 'cancelled' && new Date(e.starts_at).getTime() < Date.now()).sort((a, b) => b.starts_at.localeCompare(a.starts_at))
  let n = 0
  for (const e of past) {
    if (!attended.has(e.id)) break
    n++
  }
  return { current: n, pastCount: past.length }
}

export function MemberProfilePage() {
  const { id = '' } = useParams()
  const history = useMemberHistory(id)
  const events = useEvents()
  const h = history.data
  const s = h && events.data ? streak(h.events, events.data) : null

  return (
    <div className="mx-auto max-w-4xl">
      <Link to="/members" className="mb-4 inline-flex items-center gap-1 rounded-sm text-sm text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none">
        <ArrowLeft className="size-3.5" /> Members
      </Link>
      {history.isPending ? (
        <div aria-busy="true">
          <div className="mb-6 flex items-center gap-3">
            <Skeleton className="size-11 rounded-full" />
            <div className="space-y-1.5">
              <Skeleton className="h-5 w-40" />
              <Skeleton className="h-4 w-56" />
            </div>
          </div>
          <Skeleton className="h-48 w-full" />
        </div>
      ) : history.isError ? (
        <ErrorState error={history.error} onRetry={() => history.refetch()} />
      ) : h ? (
        <>
          <ProfileHeader profile={h.profile} />
          <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
            <StatTile label="Events attended" value={h.events.length} />
            <StatTile label="Current streak" value={s ? s.current : '—'} loading={events.isPending} hint="Consecutive recent events" accent={!!s && s.current >= 3} />
            <StatTile label="Attendance rate" value={s && s.pastCount ? formatPercent(h.events.length / s.pastCount) : '—'} loading={events.isPending} hint="Of past events" />
            <StatTile
              label="Last attended"
              value={<span className="text-base">{h.events.length ? formatDate([...h.events].sort((a, b) => b.starts_at.localeCompare(a.starts_at))[0].starts_at) : '—'}</span>}
            />
          </div>
          <Section title="Attendance history">
            <HistoryTimeline events={h.events} linkEvents />
          </Section>
        </>
      ) : null}
    </div>
  )
}
