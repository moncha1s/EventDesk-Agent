/**
 * Fixtures for mock mode, shaped like supabase/seed.sql (same names, titles, dates, rooms).
 * IDs are readable fake UUIDs, not the md5() IDs of the real seed.
 */
import type { AgentRun, Event, Profile, Proposal, Resource } from '@/lib/types'

const pad = (n: number) => String(n).padStart(12, '0')
export const ids = {
  event: (n: number) => `e0000000-0000-4000-8000-${pad(n)}`,
  member: (n: number) => `a0000000-0000-4000-8000-${pad(n)}`,
  officer: (n: number) => `f0000000-0000-4000-8000-${pad(n)}`,
}

const MEMBER_NAMES = [
  'Jordan Lee', 'Jordan Leigh', 'Amara Okafor', 'Darius Grant', 'Imani Brooks', 'Kofi Mensah',
  'Zara Williams', 'Malik Johnson', 'Nia Thompson', 'Elijah Carter', 'Aaliyah Davis',
  'Jamal Robinson', 'Simone Harris', 'Andre Mitchell', 'Kiara Lewis', 'Tobi Adeyemi',
  'Chloe Bennett', 'Marcus Reed', 'Ayana Scott', 'Isaiah Walker', 'Destiny Young', 'Xavier King',
  'Naomi Wright', 'Caleb Green', 'Jada Adams', 'Omar Nelson', 'Leila Baker', 'Trevor Hill',
  'Maya Campbell', 'Kendrick Moore', 'Sade Ogunleye', 'Victor Allen', 'Brianna Hall',
  'Dominic Price', 'Ebony Ward', 'Felix Turner', 'Gabrielle Ross', 'Hassan Ali', 'Ines Diallo',
  'Julian Foster',
]

const email = (name: string) => `${name.toLowerCase().replace(' ', '.')}@example.com`

export const profiles: Profile[] = [
  { id: ids.officer(1), full_name: 'Taylor Officer', email: 'officer1@example.com', role: 'officer' },
  { id: ids.officer(2), full_name: 'Morgan Officer', email: 'officer2@example.com', role: 'officer' },
  { id: ids.officer(3), full_name: 'Riley Officer', email: 'officer3@example.com', role: 'officer' },
  ...MEMBER_NAMES.map((full_name, i) => ({
    id: ids.member(i + 1),
    full_name,
    email: email(full_name),
    role: 'member' as const,
  })),
]

/** Eastern time: UTC-4 through October, UTC-5 from November 1, 2026. */
function nyTime(local: string) {
  const month = Number(local.slice(5, 7))
  const offset = month >= 11 ? '-05:00' : '-04:00'
  return new Date(`${local.replace(' ', 'T')}:00${offset}`)
}

const SEED_EVENTS: [string, string, string, string][] = [
  ['GBM: Fall Kickoff', '2026-09-03 18:00', 'Towne 100', 'First general body meeting of the semester.'],
  ['Resume Workshop', '2026-09-10 18:30', 'Levine 307', 'Bring a printed resume for peer review.'],
  ['Python Workshop', '2026-09-17 18:00', 'Moore 216', 'Intro to Python for engineers.'],
  ['Industry Panel: Software', '2026-09-24 18:00', 'Wu and Chen', 'Panel with alumni in software roles.'],
  ['Career Fair Prep', '2026-10-01 18:00', 'Levine 307', 'Elevator pitches and booth strategy.'],
  ['Study Hall', '2026-10-08 19:00', 'Van Pelt 4F', 'Quiet group study before midterms.'],
  ['Mock Interviews', '2026-10-15 18:00', 'Towne 309', 'Behavioral and technical mock interviews.'],
  ['Python Workshop II', '2026-10-22 18:00', 'Moore 216', 'Data analysis with pandas.'],
  ['Hackathon Info Session', '2026-10-29 18:30', 'Levine 101', 'Team formation for the spring hackathon.'],
  ['Pancake Social', '2026-11-05 10:00', 'Houston Hall', 'Breakfast social for members.'],
  ['GBM: Elections', '2026-11-12 18:00', 'Towne 100', 'Officer elections for next year.'],
  ['Alumni Mixer', '2026-11-20 18:00', 'Perelman Quad', 'Networking with chapter alumni.'],
  ['Winter Study Jam', '2026-12-03 19:00', 'Van Pelt 4F', 'Finals study session.'],
  ['GBM: Semester Wrap-Up', '2026-12-08 18:00', 'Towne 100', 'Last general body meeting of the semester.'],
]

const MIN = 60_000
export const CHECKIN_BASE = `${window.location.origin}/checkin/`

export interface MockEvent extends Omit<Event, 'attendee_count'> {
  checkin_token: string
}

function makeEvent(n: number, title: string, start: Date, location: string, description: string, resources: Resource[] = []): MockEvent {
  return {
    id: ids.event(n),
    title,
    description,
    location,
    starts_at: start.toISOString(),
    ends_at: new Date(start.getTime() + 90 * MIN).toISOString(),
    checkin_opens_at: new Date(start.getTime() - 30 * MIN).toISOString(),
    checkin_closes_at: new Date(start.getTime() + 120 * MIN).toISOString(),
    status: start.getTime() < Date.now() - 120 * MIN ? 'completed' : 'scheduled',
    resources,
    checkin_token: `demo-token-${n}`,
    checkin_url: `${CHECKIN_BASE}demo-token-${n}`,
  }
}

const slides = (n: number): Resource[] => [
  { label: 'Slides', url: `https://example.com/slides/${n}` },
  { label: 'Feedback form', url: `https://example.com/feedback/${n}` },
]

export const events: MockEvent[] = SEED_EVENTS.map(([title, starts, location, descr], i) =>
  makeEvent(i + 1, title, nyTime(starts), location, descr, [2, 3, 8].includes(i + 1) ? slides(i + 1) : []),
)

// Mock-only: an event happening right now, so /checkin/demo-token-15 is open.
events.push(
  makeEvent(15, 'Open Lab Hours', new Date(Date.now() - 15 * MIN), 'Levine 101', 'Drop-in project help (mock-only event with an open check-in window).'),
)

export function addEvent(e: Omit<MockEvent, 'id' | 'checkin_token' | 'checkin_url' | 'status'>) {
  const n = events.length + 1
  const token = `demo-token-${n}`
  const ev: MockEvent = { ...e, id: ids.event(n), status: 'scheduled', checkin_token: token, checkin_url: CHECKIN_BASE + token }
  events.push(ev)
  return ev
}

/** Small deterministic hash, so attendance is stable across reloads. */
function hash(s: string) {
  let h = 2166136261
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619)
  return Math.abs(h)
}

export interface AttendanceRow {
  event_id: string
  profile_id: string
  first_checked_in_at: string
}
export interface SubmissionRow {
  event_id: string
  profile_id: string | null
  submitted_at: string
}

export const attendance: AttendanceRow[] = []
export const submissions: SubmissionRow[] = []

events.forEach((ev, i) => {
  const n = i + 1
  if (ev.status !== 'completed') return
  const start = new Date(ev.starts_at).getTime()
  const members = profiles.filter((p) => p.role === 'member')
  // Alumni Mixer (event 12) has exactly 18 attendees: 3 officers + 15 members, as in the eval cases.
  const chosen = n === 12 ? members.filter((_, j) => j % 8 !== 3).slice(0, 15) : members.filter((p) => hash(p.id + ev.id) % 100 < 45)
  for (const p of [...profiles.filter((p) => p.role === 'officer'), ...chosen]) {
    const at = new Date(start + (hash(ev.id + p.id) % 40) * MIN).toISOString()
    attendance.push({ event_id: ev.id, profile_id: p.id, first_checked_in_at: at })
    submissions.push({ event_id: ev.id, profile_id: p.id, submitted_at: at })
    if (hash(p.id + 'dup' + ev.id) % 100 < 12) submissions.push({ event_id: ev.id, profile_id: p.id, submitted_at: at })
  }
  if (hash(ev.id + 'guest') % 3 === 0 || n === 12) {
    submissions.push({ event_id: ev.id, profile_id: null, submitted_at: ev.starts_at })
    submissions.push({ event_id: ev.id, profile_id: null, submitted_at: ev.starts_at })
  }
})

const at = (iso: string) => new Date(iso).toISOString()

export const proposals: Proposal[] = [
  {
    id: 'b0000000-0000-4000-8000-000000000001',
    run_id: 'c0000000-0000-4000-8000-000000000001',
    event_id: ids.event(11),
    kind: 'slack_post',
    channel_id: 'C07EVENTDESK',
    body: 'Thanks to the 21 members who came out to *GBM: Elections* on Thursday! Congratulations to next year\'s board. Slides and results are pinned in #general.',
    payload_sha256: '4b1f0c4c6d4a8f2e9e7c1b3a5d6f8e0a1c2b3d4e5f60718293a4b5c6d7e8f901',
    status: 'sent',
    approved_by: ids.officer(1),
    approved_at: at('2026-11-13T10:04:00-05:00'),
    created_at: at('2026-11-13T10:02:00-05:00'),
    delivery: { status: 'sent', provider_ref: '1763046240.000200', error: null },
  },
  {
    id: 'b0000000-0000-4000-8000-000000000002',
    run_id: 'c0000000-0000-4000-8000-000000000002',
    event_id: ids.event(10),
    kind: 'slack_post',
    channel_id: 'C07EVENTDESK',
    body: 'Pancake Social recap: 19 members stopped by Houston Hall. Thanks for coming!',
    payload_sha256: '9d2e1f0a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6',
    status: 'failed',
    approved_by: ids.officer(2),
    approved_at: at('2026-11-06T09:12:00-05:00'),
    created_at: at('2026-11-06T09:10:00-05:00'),
    delivery: { status: 'failed', provider_ref: null, error: 'channel_not_found: the bot is not in this channel' },
  },
  {
    id: 'b0000000-0000-4000-8000-000000000003',
    run_id: 'c0000000-0000-4000-8000-000000000003',
    event_id: ids.event(9),
    kind: 'slack_post',
    channel_id: 'C07EVENTDESK',
    body: 'Hackathon Info Session recap: 17 members joined us in Levine 101. Team sign-ups close Friday.',
    payload_sha256: '1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f809',
    status: 'unknown',
    approved_by: ids.officer(1),
    approved_at: at('2026-10-30T11:30:00-04:00'),
    created_at: at('2026-10-30T11:28:00-04:00'),
    delivery: { status: 'unknown', provider_ref: null, error: 'Slack timed out after the request was sent; delivery is unconfirmed.' },
  },
  {
    id: 'b0000000-0000-4000-8000-000000000004',
    run_id: 'c0000000-0000-4000-8000-000000000004',
    event_id: ids.event(12),
    kind: 'slack_post',
    channel_id: 'C07EVENTDESK',
    body: 'Alumni Mixer recap: 18 members and alumni connected at Perelman Quad last night. Thanks to everyone who came, and to our alumni for sharing their time!',
    payload_sha256: '7e6d5c4b3a291807f6e5d4c3b2a1908f7e6d5c4b3a291807f6e5d4c3b2a19080',
    status: 'pending',
    approved_by: null,
    approved_at: null,
    created_at: at('2026-11-21T09:15:00-05:00'),
    delivery: null,
  },
]

export const runs: AgentRun[] = [
  {
    id: 'c0000000-0000-4000-8000-000000000004',
    task: 'Close out yesterday\'s event and draft a Slack recap',
    task_type: 'closeout',
    status: 'completed',
    plan: [
      { id: 1, description: 'Find yesterday\'s event', status: 'done', revision: 0 },
      { id: 2, description: 'Get the reconciled attendance report', status: 'done', revision: 0 },
      { id: 3, description: 'Draft a recap and propose a Slack post', status: 'done', revision: 0 },
    ],
    steps: [
      { type: 'tool', step: 1, tool: 'list_events', input: { from: '2026-11-20T00:00:00-05:00', to: '2026-11-21T00:00:00-05:00' }, ok: true, latency_ms: 142, retries: 0, rejected: false, error: null, summary: '1 event: Alumni Mixer' },
      { type: 'tool', step: 2, tool: 'get_attendance_report', input: { event_id: ids.event(12) }, ok: true, latency_ms: 211, retries: 0, rejected: false, error: null, summary: '18 attendees, 23 submissions, 3 duplicates, 2 unresolved' },
      { type: 'tool', step: 3, tool: 'propose_slack_post', input: { event_id: ids.event(12), body: '…' }, ok: true, latency_ms: 96, retries: 0, rejected: false, error: null, summary: 'Proposal created (pending approval)' },
    ],
    final_output: 'Alumni Mixer (Nov 20, Perelman Quad) had 18 attendees from 23 submissions (3 duplicate scans, 2 unresolved). I drafted a Slack recap for #eventdesk-test; it is waiting for your approval.',
    model: 'claude-sonnet-5-5',
    input_tokens: 6120,
    output_tokens: 418,
    latency_ms: 7340,
    langfuse_trace_id: 'tr_7d2a91c0e4',
    created_at: at('2026-11-21T09:15:00-05:00'),
    proposal_ids: ['b0000000-0000-4000-8000-000000000004'],
  },
  {
    id: 'c0000000-0000-4000-8000-000000000005',
    task: 'How many times has Jordan Lee attended this semester?',
    task_type: 'attendance_query',
    status: 'needs_clarification',
    plan: [{ id: 1, description: 'Find the member', status: 'done', revision: 0 }],
    steps: [
      { type: 'tool', step: 1, tool: 'search_members', input: { query: 'Jordan Lee' }, ok: true, latency_ms: 88, retries: 0, rejected: false, error: null, summary: '2 matches: Jordan Lee, Jordan Leigh' },
    ],
    final_output: 'I found two members with similar names: Jordan Lee and Jordan Leigh. Which one did you mean?',
    model: 'claude-sonnet-5-5',
    input_tokens: 2210,
    output_tokens: 96,
    latency_ms: 3120,
    langfuse_trace_id: 'tr_19bc03fa77',
    created_at: at('2026-11-18T16:40:00-05:00'),
    proposal_ids: [],
  },
  {
    id: 'c0000000-0000-4000-8000-000000000006',
    task: 'What do we have on the calendar in the next two weeks?',
    task_type: 'schedule_query',
    status: 'partial',
    plan: [{ id: 1, description: 'List upcoming calendar events', status: 'failed', revision: 0 }, { id: 1, description: 'Fall back to EventDesk events', status: 'done', tool: 'list_events', revision: 1, replan_reason: 'Google Calendar timed out after 2 retries' }],
    steps: [
      { type: 'tool', step: 1, tool: 'list_calendar_events', input: { from: '2026-11-17T00:00:00-05:00', to: '2026-12-01T00:00:00-05:00' }, ok: false, latency_ms: 10020, retries: 2, rejected: false, error: 'Google Calendar timed out', summary: 'Google Calendar timed out' },
      { type: 'replan', reason: 'Google Calendar timed out after 2 retries', steps: [{ id: 1, description: 'Fall back to EventDesk events', status: 'pending' }] },
      { type: 'tool', step: 2, tool: 'list_events', input: { from: '2026-11-17T00:00:00-05:00' }, ok: true, latency_ms: 120, retries: 0, rejected: false, error: null, summary: '3 events' },
    ],
    final_output: 'Google Calendar did not respond, so this list only covers events in EventDesk: Alumni Mixer (Nov 20), Winter Study Jam (Dec 3), GBM: Semester Wrap-Up (Dec 8).',
    model: 'claude-sonnet-5-5',
    input_tokens: 4012,
    output_tokens: 201,
    latency_ms: 24800,
    langfuse_trace_id: null,
    created_at: at('2026-11-17T12:05:00-05:00'),
    proposal_ids: [],
  },
]
