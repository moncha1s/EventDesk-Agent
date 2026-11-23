import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AppShell } from '@/components/layout/AppShell'
import { Toaster } from '@/components/ui/sonner'
import { Placeholder } from '@/pages/Placeholder'

const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 15_000 } } })

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Placeholder title="Sign in" />} />
          <Route path="/checkin/:token" element={<Placeholder title="Check in" />} />
          <Route element={<AppShell />}>
            <Route index element={<Placeholder title="Dashboard" />} />
            <Route path="events" element={<Placeholder title="Events" />} />
            <Route path="events/:id" element={<Placeholder title="Event" />} />
            <Route path="members" element={<Placeholder title="Members" />} />
            <Route path="members/:id" element={<Placeholder title="Member" />} />
            <Route path="agent" element={<Placeholder title="Agent" />} />
            <Route path="approvals" element={<Placeholder title="Approvals" />} />
            <Route path="me" element={<Placeholder title="My history" />} />
          </Route>
        </Routes>
      </BrowserRouter>
      <Toaster />
    </QueryClientProvider>
  )
}
