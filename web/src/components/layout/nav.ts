import { Bot, CalendarDays, CheckCheck, LayoutDashboard, Users } from 'lucide-react'

export const officerNav = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/events', label: 'Events', icon: CalendarDays, end: false },
  { to: '/members', label: 'Members', icon: Users, end: false },
  { to: '/agent', label: 'Agent', icon: Bot, end: false },
  { to: '/approvals', label: 'Approvals', icon: CheckCheck, end: false },
]
