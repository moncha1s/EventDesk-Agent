import type { ReactNode } from 'react'
import { NavLink } from 'react-router-dom'
import type { Profile } from '@/lib/types'
import { cn } from '@/lib/utils'
import { BrandMark } from './BrandMark'
import { officerNav } from './nav'
import { TopBar } from './TopBar'

export function AppShell({ profile, children }: { profile: Profile; children: ReactNode }) {
  const officer = profile.role === 'officer'
  return (
    <div className="flex min-h-svh bg-background">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-background px-3 py-2 text-sm focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:ring-2 focus:ring-ring"
      >
        Skip to content
      </a>
      {officer && (
        <aside className="sticky top-0 hidden h-svh w-56 shrink-0 flex-col border-r bg-sidebar px-3 py-3 md:flex">
          <div className="mb-5 flex h-8 items-center gap-2 px-2">
            <BrandMark />
            <span className="text-sm font-semibold tracking-tight">EventDesk</span>
          </div>
          <nav aria-label="Main" className="flex flex-col gap-0.5">
            {officerNav.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  cn(
                    'flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm text-muted-foreground transition-colors duration-150 outline-none hover:bg-sidebar-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50',
                    isActive && 'bg-sidebar-accent font-medium text-foreground',
                  )
                }
              >
                <Icon className="size-4" aria-hidden />
                {label}
              </NavLink>
            ))}
          </nav>
        </aside>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar profile={profile} />
        <main id="main" className="min-w-0 flex-1 px-4 py-6 md:px-8">
          {children}
        </main>
      </div>
    </div>
  )
}
