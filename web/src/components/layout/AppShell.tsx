import { NavLink, Outlet } from 'react-router-dom'
import { Bot, CalendarDays, CheckCheck, LayoutDashboard, Users } from 'lucide-react'
import { cn } from '@/lib/utils'

const nav = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/events', label: 'Events', icon: CalendarDays },
  { to: '/members', label: 'Members', icon: Users },
  { to: '/agent', label: 'Agent', icon: Bot },
  { to: '/approvals', label: 'Approvals', icon: CheckCheck },
]

export function AppShell() {
  return (
    <div className="flex min-h-svh bg-background">
      <aside className="hidden w-56 shrink-0 border-r bg-sidebar px-3 py-4 md:block">
        <div className="mb-6 flex items-center gap-2 px-2">
          <span className="size-2.5 rounded-full bg-brand" aria-hidden />
          <span className="text-sm font-semibold tracking-tight">EventDesk</span>
        </div>
        <nav className="flex flex-col gap-0.5">
          {nav.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm text-muted-foreground transition-colors duration-150 hover:bg-sidebar-accent hover:text-foreground',
                  isActive && 'bg-sidebar-accent font-medium text-foreground',
                )
              }
            >
              <Icon className="size-4" />
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="min-w-0 flex-1 px-4 py-6 md:px-8">
        <Outlet />
      </main>
    </div>
  )
}
