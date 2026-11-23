import { CalendarClock, CheckCircle2, CircleCheckBig, Clock, LinkIcon, Lock, MapPin } from 'lucide-react'
import { useParams } from 'react-router-dom'
import { OtpForm } from '@/components/auth/OtpForm'
import { CheckinState } from '@/components/checkin/CheckinStates'
import { BrandMark } from '@/components/layout/BrandMark'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useAuth } from '@/lib/auth'
import { ApiError, errorMessage } from '@/lib/errors'
import { formatTime, formatWeekday } from '@/lib/format'
import { useCheckin, useCheckinInfo } from '@/lib/queries'
import type { CheckinInfo } from '@/lib/types'

function EventCard({ info }: { info: CheckinInfo }) {
  return (
    <div className="mb-6 text-center">
      <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">Check in to</p>
      <h1 className="mt-1 text-2xl font-semibold tracking-tight text-balance">{info.event_title}</h1>
      <div className="mt-2 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
        <span className="tabular inline-flex items-center gap-1">
          <Clock className="size-3.5" aria-hidden />
          {formatWeekday(info.starts_at)}, {formatTime(info.starts_at)}
        </span>
        {info.location && (
          <span className="inline-flex items-center gap-1">
            <MapPin className="size-3.5" aria-hidden />
            {info.location}
          </span>
        )}
      </div>
    </div>
  )
}

function CheckinFlow({ token, info }: { token: string; info: CheckinInfo }) {
  const { session, loading, signOut } = useAuth()
  const checkin = useCheckin(token)

  if (checkin.data) {
    const r = checkin.data
    return r.status === 'checked_in' ? (
      <CheckinState icon={CheckCircle2} tone="success" title="You’re checked in">
        <p>Welcome to {r.event_title}! You can close this page.</p>
        <p className="tabular mt-1 text-xs">at {formatTime(r.checked_in_at)}</p>
      </CheckinState>
    ) : (
      <CheckinState icon={CircleCheckBig} tone="neutral" title="Already checked in ✓">
        <p>You checked in to {r.event_title} at <span className="tabular">{formatTime(r.checked_in_at)}</span>. Nothing else to do.</p>
      </CheckinState>
    )
  }

  if (checkin.error instanceof ApiError && checkin.error.status === 409)
    return (
      <CheckinState icon={Lock} tone="warning" title="Check-in closed">
        <p>{checkin.error.message}</p>
      </CheckinState>
    )

  if (info.window === 'closed')
    return (
      <CheckinState icon={Lock} tone="warning" title="Check-in closed">
        <p>The check-in window for this event has ended. Talk to an officer if you attended.</p>
      </CheckinState>
    )

  if (info.window === 'not_yet_open')
    return (
      <CheckinState icon={CalendarClock} tone="neutral" title="Check-in isn’t open yet">
        <p>It opens shortly before the event starts. Scan the code again when you arrive.</p>
      </CheckinState>
    )

  if (loading) return <Skeleton className="h-12 w-full" />

  if (!session)
    return (
      <div>
        <p className="mb-4 text-center text-sm text-muted-foreground">Verify your email to check in. It takes a few seconds.</p>
        <OtpForm large redirectTo={window.location.href} onVerified={() => checkin.mutate()} />
      </div>
    )

  return (
    <div className="flex flex-col gap-3">
      <Button className="h-14 w-full bg-brand text-lg text-brand-foreground hover:bg-brand/85" disabled={checkin.isPending} onClick={() => checkin.mutate()}>
        {checkin.isPending ? 'Checking in…' : 'Check in'}
      </Button>
      {checkin.error && (
        <p role="alert" className="text-center text-sm text-destructive">
          {errorMessage(checkin.error)}
        </p>
      )}
      <p className="text-center text-sm text-muted-foreground">
        Signed in as <span className="font-medium text-foreground">{session.email}</span>.{' '}
        <button type="button" onClick={() => signOut()} className="inline-flex min-h-11 items-center underline underline-offset-2 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none">
          Not you?
        </button>
      </p>
    </div>
  )
}

/** Public, phone-first page that the event QR code points to. */
export function CheckinPage() {
  const { token = '' } = useParams()
  const info = useCheckinInfo(token)

  return (
    <div className="flex min-h-svh flex-col bg-background">
      <header className="flex items-center justify-center gap-2 py-5">
        <BrandMark />
        <span className="text-sm font-semibold tracking-tight">EventDesk</span>
      </header>
      <main className="mx-auto w-full max-w-sm flex-1 px-4 pb-10">
        <div className="rounded-xl border bg-card p-5">
          {info.isPending ? (
            <div className="flex flex-col items-center gap-3" aria-busy="true">
              <Skeleton className="h-3 w-20" />
              <Skeleton className="h-7 w-48" />
              <Skeleton className="h-4 w-40" />
              <Skeleton className="mt-6 h-12 w-full" />
            </div>
          ) : info.isError ? (
            <CheckinState icon={LinkIcon} tone="danger" title={info.error instanceof ApiError && info.error.status === 404 ? 'This link isn’t valid' : 'Couldn’t load check-in'}>
              <p>{errorMessage(info.error)}</p>
              {!(info.error instanceof ApiError && info.error.status === 404) && (
                <Button variant="outline" className="mt-4 h-11" onClick={() => info.refetch()}>
                  Try again
                </Button>
              )}
            </CheckinState>
          ) : (
            <>
              <EventCard info={info.data} />
              <CheckinFlow token={token} info={info.data} />
            </>
          )}
        </div>
      </main>
    </div>
  )
}
