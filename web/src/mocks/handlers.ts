/** In-memory implementation of the REST routes in docs/CONTRACTS.md, for mock mode. */
import { ApiError } from '@/lib/errors'
import { getMockSession, mockEmailIsOfficer } from '@/lib/mock-auth'
import type {
  AttendanceHistory,
  CalendarEvent,
  CheckinInfo,
  CheckinResult,
  DashboardSummary,
  Event,
  EventCreate,
  EventDetail,
  MemberSummary,
  Profile,
  Proposal,
} from '@/lib/types'
import { addEvent, attendance, events, profiles, proposals, runs, submissions, type MockEvent } from './data'
import { payloadSha256 } from './hash'

// Mock check-ins survive reloads (so a second scan shows "already checked in").
const CHECKINS_KEY = 'eventdesk.mockCheckins'
type SavedCheckin = { event_id: string; email: string; at: string }
function savedCheckins(): SavedCheckin[] {
  try {
    return JSON.parse(localStorage.getItem(CHECKINS_KEY) ?? '[]') as SavedCheckin[]
  } catch {
    return []
  }
}
function saveCheckin(c: SavedCheckin) {
  try {
    localStorage.setItem(CHECKINS_KEY, JSON.stringify([...savedCheckins(), c]))
  } catch {
    // Storage unavailable: the check-in lasts until reload.
  }
}
for (const c of savedCheckins()) {
  const p = profiles.find((x) => x.email === c.email)
  if (p && !attendance.some((a) => a.event_id === c.event_id && a.profile_id === p.id)) {
    attendance.push({ event_id: c.event_id, profile_id: p.id, first_checked_in_at: c.at })
    submissions.push({ event_id: c.event_id, profile_id: p.id, submitted_at: c.at })
  }
}

const delay = (ms: number) => new Promise((r) => setTimeout(r, ms))
const MIN = 60_000

function toEvent(e: MockEvent): Event {
  const { checkin_token: _token, ...rest } = e
  void _token
  return { ...rest, attendee_count: attendance.filter((a) => a.event_id === e.id).length }
}

function findEvent(id: string) {
  const ev = events.find((e) => e.id === id)
  if (!ev) throw new ApiError(404, 'Event not found')
  return ev
}

/** The profile for the signed-in mock user; created on first use like the real backend. */
export function currentProfile(): Profile {
  const session = getMockSession()
  if (!session) throw new ApiError(401, 'Sign in to continue')
  const email = session.user.email.toLowerCase()
  let p = profiles.find((x) => x.email === email)
  if (!p) {
    const officer = mockEmailIsOfficer(email)
    p = {
      id: `d0000000-0000-4000-8000-${String(profiles.length).padStart(12, '0')}`,
      full_name: officer ? 'Taylor Officer' : email.split('@')[0].replace(/[._]/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()),
      email,
      role: officer ? 'officer' : 'member',
    }
    profiles.push(p)
  }
  return p
}

function requireOfficer() {
  const p = currentProfile()
  if (p.role !== 'officer') throw new ApiError(403, 'Officers only')
  return p
}

function historyFor(profile: Profile): AttendanceHistory {
  const rows = attendance
    .filter((a) => a.profile_id === profile.id)
    .map((a) => {
      const ev = findEvent(a.event_id)
      return { event_id: ev.id, title: ev.title, starts_at: ev.starts_at, checked_in_at: a.first_checked_in_at }
    })
    .sort((a, b) => b.starts_at.localeCompare(a.starts_at))
  return { profile, events: rows }
}

function windowOf(e: MockEvent): CheckinInfo['window'] {
  const now = Date.now()
  if (now < new Date(e.checkin_opens_at).getTime()) return 'not_yet_open'
  if (now > new Date(e.checkin_closes_at).getTime()) return 'closed'
  return 'open'
}

function dashboard(): DashboardSummary {
  const now = new Date()
  const ym = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
  const thisMonth = ym(now)
  const monthEvents = events.filter((e) => ym(new Date(e.starts_at)) === thisMonth && new Date(e.starts_at) <= now)
  const monthIds = new Set(monthEvents.map((e) => e.id))
  const perPerson = new Map<string, number>()
  attendance.filter((a) => monthIds.has(a.event_id)).forEach((a) => perPerson.set(a.profile_id, (perPerson.get(a.profile_id) ?? 0) + 1))
  const repeat = [...perPerson.values()].filter((n) => n > 1).length
  const months = Array.from({ length: 6 }, (_, i) => ym(new Date(now.getFullYear(), now.getMonth() - 5 + i, 1)))
  return {
    events_this_month: monthEvents.length,
    unique_attendees_this_month: perPerson.size,
    repeat_attendee_rate: perPerson.size ? repeat / perPerson.size : 0,
    pending_approvals: proposals.filter((p) => p.status === 'pending').length,
    attendance_by_month: months.map((month) => {
      const ids = new Set(events.filter((e) => ym(new Date(e.starts_at)) === month).map((e) => e.id))
      return { month, attendees: new Set(attendance.filter((a) => ids.has(a.event_id)).map((a) => a.profile_id)).size }
    }),
  }
}

function calendar(): CalendarEvent[] {
  if (import.meta.env.VITE_MOCK_CALENDAR === 'off') throw new ApiError(503, 'Google Calendar is not configured (GOOGLE_CALENDAR_ID is empty)')
  const now = Date.now()
  const upcoming = events
    .filter((e) => new Date(e.starts_at).getTime() > now)
    .map((e) => ({
      id: `gcal-${e.id.slice(-4)}`,
      title: e.title,
      starts_at: e.starts_at,
      ends_at: e.ends_at,
      location: e.location ?? '',
      description: e.description ?? '',
      html_link: 'https://calendar.google.com/',
    }))
  return [
    ...upcoming,
    {
      id: 'gcal-retreat',
      title: 'Board Planning Retreat',
      starts_at: new Date(now + 9 * 24 * 60 * MIN).toISOString(),
      ends_at: new Date(now + 9 * 24 * 60 * MIN + 180 * MIN).toISOString(),
      location: 'Houston Hall 225',
      description: 'Spring semester planning (officers only).',
      html_link: 'https://calendar.google.com/',
    },
  ].sort((a, b) => a.starts_at.localeCompare(b.starts_at))
}

function findProposal(id: string) {
  const p = proposals.find((x) => x.id === id)
  if (!p) throw new ApiError(404, 'Proposal not found')
  return p
}

async function approve(id: string, body: { payload_sha256?: string }): Promise<Proposal> {
  const officer = requireOfficer()
  const p = findProposal(id)
  if (p.status !== 'pending') throw new ApiError(409, `This proposal is already ${p.status}`)
  if (body.payload_sha256 !== p.payload_sha256) throw new ApiError(409, 'The message changed since you reviewed it. Reload and approve the current version.')
  await delay(600)
  Object.assign(p, {
    status: 'sent',
    approved_by: officer.id,
    approved_at: new Date().toISOString(),
    delivery: { status: 'sent', provider_ref: `${(Date.now() / 1000).toFixed(6)}`, error: null },
  })
  return { ...p }
}

async function revise(id: string, body: { body?: string }): Promise<Proposal> {
  requireOfficer()
  const old = findProposal(id)
  if (old.status !== 'pending') throw new ApiError(409, `This proposal is already ${old.status}`)
  const text = (body.body ?? '').trim()
  if (!text) throw new ApiError(422, 'The message body cannot be empty')
  old.status = 'rejected'
  const next: Proposal = {
    ...old,
    id: crypto.randomUUID(),
    body: text,
    payload_sha256: await payloadSha256('slack_post', old.channel_id, text),
    status: 'pending',
    created_at: new Date().toISOString(),
  }
  proposals.unshift(next)
  const run = runs.find((r) => r.id === old.run_id)
  if (run) run.proposal_ids.push(next.id)
  return next
}

type Handler = (m: RegExpMatchArray, q: URLSearchParams, body: unknown) => unknown | Promise<unknown>
const routes: [string, RegExp, Handler][] = [
  ['GET', /^\/api\/me$/, () => currentProfile()],
  ['GET', /^\/api\/me\/history$/, () => historyFor(currentProfile())],
  ['GET', /^\/api\/dashboard$/, () => (requireOfficer(), dashboard())],
  [
    'GET',
    /^\/api\/events$/,
    (_m, q) => {
      requireOfficer()
      const term = (q.get('q') ?? '').toLowerCase()
      return events
        .filter((e) => !term || e.title.toLowerCase().includes(term) || (e.location ?? '').toLowerCase().includes(term))
        .sort((a, b) => b.starts_at.localeCompare(a.starts_at))
        .map(toEvent)
    },
  ],
  [
    'POST',
    /^\/api\/events$/,
    (_m, _q, body) => {
      requireOfficer()
      const b = body as EventCreate
      if (!b?.title?.trim()) throw new ApiError(422, 'Title is required')
      const start = new Date(b.starts_at).getTime()
      if (new Date(b.ends_at).getTime() <= start) throw new ApiError(422, 'The event must end after it starts')
      const ev = addEvent({
        title: b.title.trim(),
        description: b.description ?? null,
        location: b.location ?? null,
        starts_at: b.starts_at,
        ends_at: b.ends_at,
        checkin_opens_at: b.checkin_opens_at ?? new Date(start - 30 * MIN).toISOString(),
        checkin_closes_at: b.checkin_closes_at ?? new Date(start + 120 * MIN).toISOString(),
        resources: b.resources ?? [],
      })
      return toEvent(ev)
    },
  ],
  [
    'GET',
    /^\/api\/events\/([^/]+)$/,
    (m): EventDetail => {
      requireOfficer()
      const ev = findEvent(m[1])
      const rows = attendance.filter((a) => a.event_id === ev.id)
      const subs = submissions.filter((s) => s.event_id === ev.id)
      return {
        ...toEvent(ev),
        attendees: rows
          .map((a) => ({ profile_id: a.profile_id, full_name: profiles.find((p) => p.id === a.profile_id)?.full_name ?? 'Unknown', first_checked_in_at: a.first_checked_in_at }))
          .sort((a, b) => a.first_checked_in_at.localeCompare(b.first_checked_in_at)),
        submissions: subs.length,
        duplicates: subs.filter((s) => s.profile_id).length - rows.length,
        unresolved: subs.filter((s) => !s.profile_id).length,
      }
    },
  ],
  [
    'GET',
    /^\/api\/checkin\/([^/]+)$/,
    (m): CheckinInfo => {
      const ev = events.find((e) => e.checkin_token === m[1])
      if (!ev) throw new ApiError(404, 'This check-in link is not valid. Ask an officer for the current QR code.')
      return { event_title: ev.title, starts_at: ev.starts_at, location: ev.location, window: windowOf(ev) }
    },
  ],
  [
    'POST',
    /^\/api\/checkin\/([^/]+)$/,
    async (m): Promise<CheckinResult> => {
      const profile = currentProfile()
      const ev = events.find((e) => e.checkin_token === m[1])
      if (!ev) throw new ApiError(404, 'This check-in link is not valid.')
      const w = windowOf(ev)
      if (w !== 'open') {
        const when = new Date(w === 'closed' ? ev.checkin_closes_at : ev.checkin_opens_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
        throw new ApiError(409, w === 'closed' ? `Check-in for ${ev.title} closed at ${when}` : `Check-in for ${ev.title} opens at ${when}`)
      }
      await delay(400)
      const now = new Date().toISOString()
      submissions.push({ event_id: ev.id, profile_id: profile.id, submitted_at: now })
      const existing = attendance.find((a) => a.event_id === ev.id && a.profile_id === profile.id)
      if (existing) return { status: 'already_checked_in', event_title: ev.title, checked_in_at: existing.first_checked_in_at }
      attendance.push({ event_id: ev.id, profile_id: profile.id, first_checked_in_at: now })
      saveCheckin({ event_id: ev.id, email: profile.email, at: now })
      return { status: 'checked_in', event_title: ev.title, checked_in_at: now }
    },
  ],
  [
    'GET',
    /^\/api\/members$/,
    (_m, q): MemberSummary[] => {
      requireOfficer()
      const term = (q.get('q') ?? '').toLowerCase()
      return profiles
        .filter((p) => !term || p.full_name.toLowerCase().includes(term) || p.email.includes(term))
        .map((p) => {
          const h = historyFor(p).events
          return { id: p.id, full_name: p.full_name, email: p.email, events_attended: h.length, last_attended_at: h[0]?.starts_at ?? null }
        })
        .sort((a, b) => a.full_name.localeCompare(b.full_name))
    },
  ],
  [
    'GET',
    /^\/api\/members\/([^/]+)\/history$/,
    (m) => {
      requireOfficer()
      const p = profiles.find((x) => x.id === m[1])
      if (!p) throw new ApiError(404, 'Member not found')
      return historyFor(p)
    },
  ],
  ['GET', /^\/api\/calendar\/upcoming$/, () => (requireOfficer(), calendar())],
  [
    'GET',
    /^\/api\/proposals$/,
    (_m, q) => {
      requireOfficer()
      const status = q.get('status')
      return proposals.filter((p) => !status || p.status === status).map((p) => ({ ...p }))
    },
  ],
  ['POST', /^\/api\/proposals\/([^/]+)\/approve$/, (m, _q, b) => approve(m[1], b as { payload_sha256?: string })],
  [
    'POST',
    /^\/api\/proposals\/([^/]+)\/reject$/,
    (m) => {
      requireOfficer()
      const p = findProposal(m[1])
      if (p.status !== 'pending') throw new ApiError(409, `This proposal is already ${p.status}`)
      p.status = 'rejected'
      return { ...p }
    },
  ],
  ['POST', /^\/api\/proposals\/([^/]+)\/revise$/, (m, _q, b) => revise(m[1], b as { body?: string })],
  [
    'GET',
    /^\/api\/agent\/runs$/,
    (_m, q) => {
      requireOfficer()
      const limit = Number(q.get('limit') ?? 20)
      return [...runs].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, limit)
    },
  ],
  [
    'GET',
    /^\/api\/agent\/runs\/([^/]+)$/,
    (m) => {
      requireOfficer()
      const run = runs.find((r) => r.id === m[1])
      if (!run) throw new ApiError(404, 'Run not found')
      return run
    },
  ],
]

export async function mockRequest(method: string, path: string, body?: unknown): Promise<unknown> {
  const url = new URL(path, window.location.origin)
  await delay(150 + Math.random() * 250)
  for (const [m, re, handler] of routes) {
    if (m !== method.toUpperCase()) continue
    const match = url.pathname.match(re)
    if (match) return structuredClone(await handler(match, url.searchParams, body))
  }
  throw new ApiError(404, `No mock for ${method} ${url.pathname}`)
}
