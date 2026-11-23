import { Bot, LineChart } from 'lucide-react'
import { Link } from 'react-router-dom'
import { RecentRuns } from '@/components/agent/RecentRuns'
import { EmptyState } from '@/components/common/EmptyState'
import { ErrorState } from '@/components/common/ErrorState'
import { PageHeader } from '@/components/common/PageHeader'
import { Section } from '@/components/common/Section'
import { StatTile } from '@/components/common/StatTile'
import { AttendanceTrend } from '@/components/dashboard/AttendanceTrend'
import { UpcomingCalendar } from '@/components/dashboard/UpcomingCalendar'
import { buttonVariants } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { formatPercent } from '@/lib/format'
import { useDashboard } from '@/lib/queries'
import { cn } from '@/lib/utils'

export function DashboardPage() {
  const dash = useDashboard()
  const d = dash.data
  const loading = dash.isPending

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Dashboard"
        description="Attendance and activity for this month."
        actions={
          <Link to="/agent" className={cn(buttonVariants({ variant: 'outline', size: 'sm' }))}>
            <Bot /> Ask the agent
          </Link>
        }
      />

      {dash.isError ? (
        <ErrorState error={dash.error} onRetry={() => dash.refetch()} className="mb-4" />
      ) : (
        <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatTile label="Events this month" value={d?.events_this_month} loading={loading} />
          <StatTile label="Unique attendees" value={d?.unique_attendees_this_month} loading={loading} hint="This month" />
          <StatTile label="Repeat-attendee rate" value={d ? formatPercent(d.repeat_attendee_rate) : null} loading={loading} hint="Came to 2+ events" />
          <Link
            to="/approvals"
            className="rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
            aria-label={`Pending approvals: ${d?.pending_approvals ?? 'loading'}. Open the approvals inbox.`}
          >
            <StatTile
              label="Pending approvals"
              value={d?.pending_approvals}
              loading={loading}
              accent={!!d?.pending_approvals}
              hint={d?.pending_approvals ? 'Review in Approvals →' : 'All caught up'}
              className="h-full transition-colors duration-150 hover:bg-muted/50"
            />
          </Link>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <Section title="Attendance trend" description="Unique attendees per month, last 6 months" className="lg:col-span-2">
          {loading ? (
            <Skeleton className="h-56 w-full" />
          ) : d && d.attendance_by_month.some((m) => m.attendees > 0) ? (
            <AttendanceTrend data={d.attendance_by_month} />
          ) : (
            <EmptyState icon={LineChart} title="No attendance yet" description="Check-ins will chart here month by month." />
          )}
        </Section>
        <Section title="Upcoming" description="Google Calendar, next 14 days">
          <UpcomingCalendar />
        </Section>
        <Section
          title="Recent agent runs"
          className="lg:col-span-3"
          actions={
            <Link to="/agent" className={cn(buttonVariants({ variant: 'ghost', size: 'xs' }))}>
              Open console
            </Link>
          }
        >
          <RecentRuns limit={5} />
        </Section>
      </div>
    </div>
  )
}
