import { useState } from 'react'
import { Users } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { PageHeader } from '@/components/common/PageHeader'
import { SearchInput } from '@/components/common/SearchInput'
import { TableSkeleton } from '@/components/common/TableSkeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { formatDate } from '@/lib/format'
import { useMembers } from '@/lib/queries'
import { useDebounced } from '@/lib/use-debounced'

export function MembersPage() {
  const [q, setQ] = useState('')
  const query = useDebounced(q.trim())
  const members = useMembers(query)
  const navigate = useNavigate()

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Members"
        description={members.data && !query ? <span className="tabular">{members.data.length} people in the chapter</span> : 'Search the chapter roster.'}
      />
      <SearchInput value={q} onChange={setQ} label="Search members" placeholder="Search by name or email" className="mb-3 max-w-sm" />
      <div className="rounded-lg border bg-card">
        {members.isPending ? (
          <TableSkeleton rows={8} />
        ) : members.isError ? (
          <ErrorState error={members.error} onRetry={() => members.refetch()} className="m-4" />
        ) : !members.data.length ? (
          <EmptyState icon={Users} title={query ? `No members match “${query}”` : 'No members yet'} description={query ? 'Try part of a first or last name.' : 'Members appear after their first check-in.'} className="m-4 border-0" />
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead className="hidden md:table-cell">Email</TableHead>
                <TableHead className="text-right">Events</TableHead>
                <TableHead className="hidden text-right sm:table-cell">Last attended</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {members.data.map((m) => (
                <TableRow key={m.id} className="cursor-pointer" onClick={() => navigate(`/members/${m.id}`)}>
                  <TableCell className="max-w-0 w-full sm:w-auto sm:max-w-none">
                    <Link to={`/members/${m.id}`} className="block truncate font-medium outline-none hover:underline focus-visible:underline" onClick={(e) => e.stopPropagation()}>
                      {m.full_name}
                    </Link>
                  </TableCell>
                  <TableCell className="hidden text-muted-foreground md:table-cell">{m.email}</TableCell>
                  <TableCell className="tabular text-right">{m.events_attended}</TableCell>
                  <TableCell className="tabular hidden text-right whitespace-nowrap text-muted-foreground sm:table-cell">
                    {m.last_attended_at ? formatDate(m.last_attended_at) : '—'}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </div>
    </div>
  )
}
