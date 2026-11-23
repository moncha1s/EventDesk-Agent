import { CalendarOff, CalendarX2, ExternalLink } from 'lucide-react'
import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { Skeleton } from '@/components/ui/skeleton'
import { ApiError } from '@/lib/errors'
import { formatTime, formatWeekday } from '@/lib/format'
import { useCalendarUpcoming } from '@/lib/queries'

export function UpcomingCalendar() {
  const cal = useCalendarUpcoming(14)

  if (cal.isPending)
    return (
      <ul className="flex flex-col gap-3" aria-hidden>
        {[0, 1, 2].map((i) => (
          <li key={i} className="flex gap-3">
            <Skeleton className="h-9 w-12" />
            <div className="flex-1 space-y-1.5">
              <Skeleton className="h-4 w-3/4" />
              <Skeleton className="h-3 w-1/2" />
            </div>
          </li>
        ))}
      </ul>
    )

  if (cal.isError) {
    if (cal.error instanceof ApiError && cal.error.status === 503)
      return (
        <EmptyState
          icon={CalendarOff}
          title="Calendar not connected"
          description={cal.error.message || 'Connect Google Calendar on the backend to see upcoming events here.'}
          className="py-8"
        />
      )
    return <ErrorState error={cal.error} onRetry={() => cal.refetch()} />
  }

  if (!cal.data.length)
    return <EmptyState icon={CalendarX2} title="Nothing in the next 14 days" description="Events on the club calendar will show up here." className="py-8" />

  return (
    <ul className="-my-1 divide-y">
      {cal.data.slice(0, 6).map((e) => (
        <li key={e.id} className="flex items-start gap-3 py-2.5">
          <div className="tabular w-14 shrink-0 text-xs text-muted-foreground">
            <p>{formatWeekday(e.starts_at).split(',')[0]}</p>
            <p className="text-foreground">{formatWeekday(e.starts_at).split(', ')[1]}</p>
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium">{e.title}</p>
            <p className="tabular truncate text-xs text-muted-foreground">
              {formatTime(e.starts_at)}
              {e.location ? ` · ${e.location}` : ''}
            </p>
          </div>
          {e.html_link && (
            <a
              href={e.html_link}
              target="_blank"
              rel="noreferrer"
              className="rounded-sm p-1 text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none"
              aria-label={`Open ${e.title} in Google Calendar`}
            >
              <ExternalLink className="size-3.5" />
            </a>
          )}
        </li>
      ))}
    </ul>
  )
}
