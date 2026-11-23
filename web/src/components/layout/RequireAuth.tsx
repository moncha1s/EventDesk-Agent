import { Suspense } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { ErrorState } from '@/components/common/ErrorState'
import { Skeleton } from '@/components/ui/skeleton'
import { useAuth } from '@/lib/auth'
import { ApiError } from '@/lib/errors'
import { useMe } from '@/lib/queries'
import { AppShell } from './AppShell'

function ShellSkeleton() {
  return (
    <div className="flex min-h-svh" aria-busy="true" aria-label="Loading">
      <div className="hidden w-56 border-r bg-sidebar md:block" />
      <div className="flex-1 px-4 py-6 md:px-8">
        <Skeleton className="h-6 w-40" />
        <Skeleton className="mt-6 h-32 w-full max-w-6xl" />
      </div>
    </div>
  )
}

/**
 * Route guard: unauthenticated -> /login; members -> /me only; officers get the full shell.
 * The role always comes from GET /api/me, never from the client.
 */
export function RequireAuth() {
  const { session, loading, signOut } = useAuth()
  const location = useLocation()
  const me = useMe(!!session)

  if (loading || (session && me.isPending)) return <ShellSkeleton />
  if (!session) {
    const next = location.pathname + location.search
    return <Navigate to={next === '/' ? '/login' : `/login?next=${encodeURIComponent(next)}`} replace />
  }
  if (me.isError) {
    if (me.error instanceof ApiError && me.error.status === 401) {
      void signOut()
      return <Navigate to="/login" replace />
    }
    return (
      <div className="mx-auto max-w-md px-4 py-16">
        <ErrorState error={me.error} onRetry={() => me.refetch()} />
      </div>
    )
  }
  if (!me.data) return <ShellSkeleton />
  if (me.data.role !== 'officer' && location.pathname !== '/me') return <Navigate to="/me" replace />

  return (
    <AppShell profile={me.data}>
      <Suspense fallback={<Skeleton className="h-6 w-40" />}>
        <Outlet />
      </Suspense>
    </AppShell>
  )
}
