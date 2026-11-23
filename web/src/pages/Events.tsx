import { useState } from 'react'
import { CalendarPlus } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { PageHeader } from '@/components/common/PageHeader'
import { SearchInput } from '@/components/common/SearchInput'
import { StatusBadge } from '@/components/common/StatusBadge'
import { TableSkeleton } from '@/components/common/TableSkeleton'
import { CreateEventDialog } from '@/components/events/CreateEventDialog'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { formatDate, formatTimeRange } from '@/lib/format'
import { useEvents } from '@/lib/queries'
import { useDebounced } from '@/lib/use-debounced'

export function EventsPage() {
  const [q, setQ] = useState('')
  const query = useDebounced(q.trim())
  const events = useEvents(query)
  const navigate = useNavigate()

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader title="Events" description="Every event with its check-in link and attendance." actions={<CreateEventDialog />} />
      <SearchInput value={q} onChange={setQ} label="Search events" placeholder="Search by title or room" className="mb-3 max-w-sm" />

      <div className="rounded-lg border bg-card">
        {events.isPending ? (
          <TableSkeleton />
        ) : events.isError ? (
          <ErrorState error={events.error} onRetry={() => events.refetch()} className="m-4" />
        ) : !events.data.length ? (
          <EmptyState
            icon={CalendarPlus}
            title={query ? `No events match “${query}”` : 'No events yet'}
            description={query ? 'Try a different title or room.' : 'Create an event to get a QR check-in link.'}
            className="m-4 border-0"
          />
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Event</TableHead>
                <TableHead className="hidden sm:table-cell">Date</TableHead>
                <TableHead className="hidden md:table-cell">Location</TableHead>
                <TableHead className="hidden sm:table-cell">Status</TableHead>
                <TableHead className="text-right">Attendees</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {events.data.map((e) => (
                <TableRow key={e.id} className="cursor-pointer" onClick={() => navigate(`/events/${e.id}`)}>
                  <TableCell className="max-w-0 w-full sm:w-auto sm:max-w-none">
                    <Link to={`/events/${e.id}`} className="block truncate font-medium outline-none hover:underline focus-visible:underline" onClick={(ev) => ev.stopPropagation()}>
                      {e.title}
                    </Link>
                    <span className="tabular block truncate text-xs text-muted-foreground sm:hidden">
                      {formatDate(e.starts_at)} · {e.status}
                    </span>
                  </TableCell>
                  <TableCell className="tabular hidden whitespace-nowrap sm:table-cell">
                    {formatDate(e.starts_at)}
                    <span className="block text-xs text-muted-foreground">{formatTimeRange(e.starts_at, e.ends_at)}</span>
                  </TableCell>
                  <TableCell className="hidden text-muted-foreground md:table-cell">{e.location || '—'}</TableCell>
                  <TableCell className="hidden sm:table-cell">
                    <StatusBadge status={e.status} />
                  </TableCell>
                  <TableCell className="tabular text-right">{e.attendee_count}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </div>
    </div>
  )
}
