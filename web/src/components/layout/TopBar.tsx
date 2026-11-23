import { ChevronsUpDown, Menu } from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { USE_MOCKS, useFallbackCount } from '@/lib/mock-mode'
import type { Profile } from '@/lib/types'
import { BrandMark } from './BrandMark'
import { officerNav } from './nav'
import { UserMenu } from './UserMenu'

function MobileNav() {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  return (
    <DropdownMenu>
      <DropdownMenuTrigger render={<Button variant="ghost" size="icon-sm" className="md:hidden" aria-label="Open navigation" />}>
        <Menu />
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-48">
        {officerNav.map(({ to, label, icon: Icon, end }) => {
          const active = end ? pathname === to : pathname.startsWith(to)
          return (
            <DropdownMenuItem key={to} onClick={() => navigate(to)} className={active ? 'font-medium' : undefined}>
              <Icon /> {label}
            </DropdownMenuItem>
          )
        })}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

function OrgSwitcher() {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger render={<Button variant="ghost" size="sm" className="max-w-48 gap-1.5 px-2" />}>
        <span className="truncate">NSBE Demo Chapter</span>
        <ChevronsUpDown className="text-muted-foreground" />
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-56">
        <DropdownMenuGroup>
          <DropdownMenuLabel>Organizations</DropdownMenuLabel>
          <DropdownMenuItem>NSBE Demo Chapter</DropdownMenuItem>
          <DropdownMenuItem disabled>Multi-org support is future work</DropdownMenuItem>
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

function MockBadge() {
  const fallbacks = useFallbackCount()
  if (!USE_MOCKS && !fallbacks) return null
  const text = USE_MOCKS ? 'Mock data' : `Mock data · ${fallbacks} route${fallbacks === 1 ? '' : 's'}`
  return (
    <span
      className="hidden rounded-md border border-dashed px-1.5 py-0.5 text-xs text-muted-foreground sm:inline"
      title={USE_MOCKS ? 'VITE_USE_MOCKS=true: all data is served from web/src/mocks' : 'Some API routes are not built yet; their data comes from fixtures'}
    >
      {text}
    </span>
  )
}

export function TopBar({ profile }: { profile: Profile }) {
  const officer = profile.role === 'officer'
  return (
    <header className="sticky top-0 z-30 flex h-12 shrink-0 items-center gap-2 border-b bg-background px-3 md:px-6">
      {officer ? <MobileNav /> : null}
      <span className="flex items-center gap-2 md:hidden">
        <BrandMark />
        {!officer && <span className="text-sm font-semibold tracking-tight">EventDesk</span>}
      </span>
      {officer ? <OrgSwitcher /> : <span className="hidden text-sm font-semibold tracking-tight md:inline">EventDesk</span>}
      <div className="ml-auto flex items-center gap-2">
        <MockBadge />
        <UserMenu profile={profile} />
      </div>
    </header>
  )
}
