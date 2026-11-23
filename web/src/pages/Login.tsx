import { Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { OtpForm } from '@/components/auth/OtpForm'
import { BrandMark } from '@/components/layout/BrandMark'
import { Skeleton } from '@/components/ui/skeleton'
import { useAuth } from '@/lib/auth'

/** Only allow same-app paths as the post-login destination. */
function safeNext(next: string | null) {
  return next && next.startsWith('/') && !next.startsWith('//') ? next : '/'
}

export function LoginPage() {
  const { session, loading } = useAuth()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const next = safeNext(params.get('next'))

  if (!loading && session) return <Navigate to={next} replace />

  return (
    <div className="flex min-h-svh items-center justify-center bg-background px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex flex-col items-center gap-3 text-center">
          <BrandMark className="size-8" />
          <div>
            <h1 className="text-lg font-semibold tracking-tight">Sign in to EventDesk</h1>
            <p className="mt-1 text-sm text-muted-foreground">We’ll email you a one-time code.</p>
          </div>
        </div>
        <div className="rounded-lg border bg-card p-5">
          {loading ? (
            <div className="flex flex-col gap-3">
              <Skeleton className="h-4 w-16" />
              <Skeleton className="h-8 w-full" />
              <Skeleton className="h-8 w-full" />
            </div>
          ) : (
            <OtpForm redirectTo={`${window.location.origin}${next}`} onVerified={() => navigate(next, { replace: true })} />
          )}
        </div>
      </div>
    </div>
  )
}
