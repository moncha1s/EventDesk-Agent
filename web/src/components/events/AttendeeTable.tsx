import { UserRoundX } from 'lucide-react'
import { Link } from 'react-router-dom'
import { EmptyState } from '@/components/common/EmptyState'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { formatDateTime } from '@/lib/format'
import type { Attendee } from '@/lib/types'

export function AttendeeTable({ attendees }: { attendees: Attendee[] }) {
  if (!attendees.length)
    return <EmptyState icon={UserRoundX} title="No check-ins yet" description="Attendees appear here within a few seconds of scanning." className="m-4" />
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead className="w-10 text-right">#</TableHead>
          <TableHead>Name</TableHead>
          <TableHead className="text-right">Checked in</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {attendees.map((a, i) => (
          <TableRow key={a.profile_id}>
            <TableCell className="tabular text-right text-muted-foreground">{i + 1}</TableCell>
            <TableCell className="max-w-0 w-full">
              <Link to={`/members/${a.profile_id}`} className="block truncate outline-none hover:underline focus-visible:underline">
                {a.full_name}
              </Link>
            </TableCell>
            <TableCell className="tabular text-right whitespace-nowrap text-muted-foreground">{formatDateTime(a.first_checked_in_at)}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
