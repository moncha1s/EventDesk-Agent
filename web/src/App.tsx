import { BrowserRouter, Link, Route, Routes } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AuthProvider } from '@/components/auth/AuthProvider'
import { EmptyState } from '@/components/common/EmptyState'
import { RequireAuth } from '@/components/layout/RequireAuth'
import { Toaster } from '@/components/ui/sonner'
import { TooltipProvider } from '@/components/ui/tooltip'
import { SearchX } from 'lucide-react'
import { lazy, Suspense } from 'react'
import { Skeleton } from '@/components/ui/skeleton'

// Route-level code splitting keeps the check-in page light on phones.
const AgentPage = lazy(() => import('@/pages/Agent').then((m) => ({ default: m.AgentPage })))
const ApprovalsPage = lazy(() => import('@/pages/Approvals').then((m) => ({ default: m.ApprovalsPage })))
const CheckinPage = lazy(() => import('@/pages/Checkin').then((m) => ({ default: m.CheckinPage })))
const DashboardPage = lazy(() => import('@/pages/Dashboard').then((m) => ({ default: m.DashboardPage })))
const EventDetailPage = lazy(() => import('@/pages/EventDetail').then((m) => ({ default: m.EventDetailPage })))
const EventsPage = lazy(() => import('@/pages/Events').then((m) => ({ default: m.EventsPage })))
const LoginPage = lazy(() => import('@/pages/Login').then((m) => ({ default: m.LoginPage })))
const MemberProfilePage = lazy(() => import('@/pages/MemberProfile').then((m) => ({ default: m.MemberProfilePage })))
const MembersPage = lazy(() => import('@/pages/Members').then((m) => ({ default: m.MembersPage })))
const MyHistoryPage = lazy(() => import('@/pages/MyHistory').then((m) => ({ default: m.MyHistoryPage })))

const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 15_000, refetchOnWindowFocus: false } } })

function NotFound() {
  return (
    <EmptyState
      icon={SearchX}
      title="Page not found"
      description={<Link to="/" className="underline underline-offset-2">Back to the dashboard</Link>}
      className="mx-auto mt-10 max-w-md"
    />
  )
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <TooltipProvider>
          <BrowserRouter>
            <Suspense fallback={<Skeleton className="m-6 h-8 w-48" />}>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/checkin/:token" element={<CheckinPage />} />
              <Route element={<RequireAuth />}>
                <Route index element={<DashboardPage />} />
                <Route path="events" element={<EventsPage />} />
                <Route path="events/:id" element={<EventDetailPage />} />
                <Route path="members" element={<MembersPage />} />
                <Route path="members/:id" element={<MemberProfilePage />} />
                <Route path="agent" element={<AgentPage />} />
                <Route path="approvals" element={<ApprovalsPage />} />
                <Route path="me" element={<MyHistoryPage />} />
                <Route path="*" element={<NotFound />} />
              </Route>
            </Routes>
            </Suspense>
          </BrowserRouter>
        </TooltipProvider>
      </AuthProvider>
      <Toaster />
    </QueryClientProvider>
  )
}
