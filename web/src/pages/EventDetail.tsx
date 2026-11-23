import { ArrowLeft, Bot, CalendarDays, Link2, MapPin } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ErrorState } from '@/components/common/ErrorState'
import { Section } from '@/components/common/Section'
import { StatTile } from '@/components/common/StatTile'
import { StatusBadge } from '@/components/common/StatusBadge'
import { TableSkeleton } from '@/components/common/TableSkeleton'
import { AttendeeTable } from '@/components/events/AttendeeTable'
import { QrCard } from '@/components/events/QrCard'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { formatDateTime, formatTimeRange, formatWeekday } from '@/lib/format'
import { useEvent } from '@/lib/queries'
import { closeoutTask } from '@/lib/tasks'
import type { EventDetail } from '@/lib/types'


function Header({ ev }: { ev: EventDetail }) {
  const navigate = useNavigate()
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-xl font-semibold tracking-tight">{ev.title}</h1>
          <StatusBadge status={ev.status} />
        </div>
        <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted-foreground">
          <span className="tabular inline-flex items-center gap-1.5">
            <CalendarDays className="size-3.5" aria-hidden />
            {formatWeekday(ev.starts_at)} · {formatTimeRange(ev.starts_at, ev.ends_at)}
          </span>
          {ev.location && (
            <span className="inline-flex items-center gap-1.5">
              <MapPin className="size-3.5" aria-hidden />
              {ev.location}
            </span>
          )}
        </div>
        {ev.description && <p className="mt-2 max-w-2xl text-sm">{ev.description}</p>}
        {ev.resources.length > 0 && (
          <ul className="mt-2 flex flex-wrap gap-2">
            {ev.resources.map((r) => (
              <li key={r.url}>
                <a href={r.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none">
                  <Link2 className="size-3" aria-hidden /> {r.label}
                </a>
              </li>
            ))}
          </ul>
        )}
      </div>
      <Button className="bg-brand text-brand-foreground hover:bg-brand/85" onClick={() => navigate(`/agent?task=${encodeURIComponent(closeoutTask(ev.title))}`)}>
        <Bot /> Close out with agent
      </Button>
    </div>
  )
}

function LoadingDetail() {
  return (
    <div aria-busy="true">
      <Skeleton className="h-7 w-64" />
      <Skeleton className="mt-2 h-4 w-80 max-w-full" />
      <div className="mt-6 grid grid-cols-2 gap-3 md:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-[74px]" />
        ))}
      </div>
      <div className="mt-4 rounded-lg border">
        <TableSkeleton />
      </div>
    </div>
  )
}

export function EventDetailPage() {
  const { id = '' } = useParams()
  const event = useEvent(id, { live: true })
  const ev = event.data

  return (
    <div className="mx-auto max-w-6xl">
      <Link to="/events" className="mb-4 inline-flex items-center gap-1 rounded-sm text-sm text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none">
        <ArrowLeft className="size-3.5" /> Events
      </Link>
      {event.isPending ? (
        <LoadingDetail />
      ) : event.isError ? (
        <ErrorState error={event.error} onRetry={() => event.refetch()} />
      ) : ev ? (
        <>
          <Header ev={ev} />
          <div className="grid gap-4 lg:grid-cols-[1fr_18rem]">
            <div className="flex min-w-0 flex-col gap-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-2 xl:grid-cols-4">
                <StatTile
                  label="Checked in"
                  value={ev.attendee_count}
                  accent
                  hint={
                    <span className="inline-flex items-center gap-1.5">
                      <span className="size-1.5 rounded-full bg-emerald-500" aria-hidden />
                      Live · updates every 5s
                    </span>
                  }
                />
                <StatTile label="Submissions" value={ev.submissions} hint="Every scan, raw" />
                <StatTile label="Duplicates" value={ev.duplicates} hint="Repeat scans ignored" />
                <StatTile label="Unresolved" value={ev.unresolved} hint="Not matched to a member" />
              </div>
              <Section title="Attendees" description={`Window ${formatDateTime(ev.checkin_opens_at)} – ${formatDateTime(ev.checkin_closes_at)}`} bodyClassName="p-0">
                <AttendeeTable attendees={ev.attendees} />
              </Section>
            </div>
            <div className="order-first lg:order-none">
              <QrCard url={ev.checkin_url} title={ev.title} />
            </div>
          </div>
        </>
      ) : null}
    </div>
  )
}
