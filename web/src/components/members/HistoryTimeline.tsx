import { CalendarX2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { EmptyState } from '@/components/common/EmptyState'
import { formatDate, formatTime } from '@/lib/format'
import type { HistoryEntry } from '@/lib/types'

/** Vertical timeline of attended events, newest first. */
export function HistoryTimeline({ events, linkEvents }: { events: HistoryEntry[]; linkEvents?: boolean }) {
  if (!events.length)
    return <EmptyState icon={CalendarX2} title="No check-ins yet" description="Events appear here after a QR check-in." />

  const sorted = [...events].sort((a, b) => b.starts_at.localeCompare(a.starts_at))
  return (
    <ol className="relative ml-1.5 border-l">
      {sorted.map((e) => (
        <li key={e.event_id} className="relative pb-4 pl-5 last:pb-0">
          <span className="absolute top-1.5 -left-[4.5px] size-2 rounded-full border border-background bg-brand" aria-hidden />
          {linkEvents ? (
            <Link to={`/events/${e.event_id}`} className="text-sm font-medium outline-none hover:underline focus-visible:underline">
              {e.title}
            </Link>
          ) : (
            <p className="text-sm font-medium">{e.title}</p>
          )}
          <p className="tabular text-xs text-muted-foreground">
            {formatDate(e.starts_at)} · checked in {formatTime(e.checked_in_at)}
          </p>
        </li>
      ))}
    </ol>
  )
}
