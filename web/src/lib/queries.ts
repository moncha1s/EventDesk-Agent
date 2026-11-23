import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './api'
import { ApiError } from './errors'
import type {
  AgentRun,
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
  ProposalStatus,
} from './types'

const qs = (params: Record<string, string | number | undefined>) => {
  const s = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') s.set(k, String(v))
  const str = s.toString()
  return str ? `?${str}` : ''
}

const post = <T>(path: string, body?: unknown) =>
  api<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) })

export const keys = {
  me: ['me'] as const,
  myHistory: ['me', 'history'] as const,
  dashboard: ['dashboard'] as const,
  events: (q?: string) => ['events', q ?? ''] as const,
  event: (id: string) => ['event', id] as const,
  checkin: (token: string) => ['checkin', token] as const,
  members: (q?: string) => ['members', q ?? ''] as const,
  memberHistory: (id: string) => ['members', id, 'history'] as const,
  calendar: (days: number) => ['calendar', days] as const,
  proposals: (status?: ProposalStatus) => ['proposals', status ?? 'all'] as const,
  runs: (limit: number) => ['agent-runs', limit] as const,
  run: (id: string) => ['agent-run', id] as const,
}

/** Don't retry errors the user can't fix by waiting. */
const retry = (count: number, err: unknown) =>
  count < 2 && !(err instanceof ApiError && err.status >= 400 && err.status < 500) && !(err instanceof ApiError && err.status === 503)

export function useMe(enabled = true) {
  return useQuery({ queryKey: keys.me, queryFn: () => api<Profile>('/api/me'), enabled, retry, staleTime: 5 * 60_000 })
}

export function useMyHistory() {
  return useQuery({ queryKey: keys.myHistory, queryFn: () => api<AttendanceHistory>('/api/me/history'), retry })
}

export function useDashboard() {
  return useQuery({ queryKey: keys.dashboard, queryFn: () => api<DashboardSummary>('/api/dashboard'), retry })
}

export function useEvents(q?: string) {
  return useQuery({
    queryKey: keys.events(q),
    queryFn: () => api<Event[]>(`/api/events${qs({ q })}`),
    placeholderData: keepPreviousData,
    retry,
  })
}

export function useEvent(id: string, opts: { live?: boolean } = {}) {
  return useQuery({
    queryKey: keys.event(id),
    queryFn: () => api<EventDetail>(`/api/events/${id}`),
    refetchInterval: opts.live ? 5_000 : false,
    retry,
  })
}

export function useCreateEvent() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: EventCreate) => post<Event>('/api/events', body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['events'] })
      qc.invalidateQueries({ queryKey: keys.dashboard })
    },
  })
}

export function useCheckinInfo(token: string) {
  return useQuery({ queryKey: keys.checkin(token), queryFn: () => api<CheckinInfo>(`/api/checkin/${token}`), retry })
}

export function useCheckin(token: string) {
  return useMutation({ mutationFn: () => post<CheckinResult>(`/api/checkin/${token}`) })
}

export function useMembers(q?: string) {
  return useQuery({
    queryKey: keys.members(q),
    queryFn: () => api<MemberSummary[]>(`/api/members${qs({ q })}`),
    placeholderData: keepPreviousData,
    retry,
  })
}

export function useMemberHistory(id: string) {
  return useQuery({ queryKey: keys.memberHistory(id), queryFn: () => api<AttendanceHistory>(`/api/members/${id}/history`), retry })
}

export function useCalendarUpcoming(days = 14) {
  return useQuery({ queryKey: keys.calendar(days), queryFn: () => api<CalendarEvent[]>(`/api/calendar/upcoming${qs({ days })}`), retry })
}

export function useProposals(status?: ProposalStatus) {
  return useQuery({ queryKey: keys.proposals(status), queryFn: () => api<Proposal[]>(`/api/proposals${qs({ status })}`), retry })
}

export function useAgentRuns(limit = 20) {
  return useQuery({ queryKey: keys.runs(limit), queryFn: () => api<AgentRun[]>(`/api/agent/runs${qs({ limit })}`), retry })
}

export function useAgentRun(id: string | undefined) {
  return useQuery({
    queryKey: keys.run(id ?? ''),
    queryFn: () => api<AgentRun>(`/api/agent/runs/${id}`),
    enabled: !!id,
    retry,
  })
}

function useInvalidateProposals() {
  const qc = useQueryClient()
  return () => {
    qc.invalidateQueries({ queryKey: ['proposals'] })
    qc.invalidateQueries({ queryKey: keys.dashboard })
  }
}

export function useApproveProposal() {
  const invalidate = useInvalidateProposals()
  return useMutation({
    mutationFn: ({ id, payload_sha256 }: { id: string; payload_sha256: string }) =>
      post<Proposal>(`/api/proposals/${id}/approve`, { payload_sha256 }),
    onSettled: invalidate,
  })
}

export function useRejectProposal() {
  const invalidate = useInvalidateProposals()
  return useMutation({ mutationFn: (id: string) => post<Proposal>(`/api/proposals/${id}/reject`), onSettled: invalidate })
}

export function useReviseProposal() {
  const invalidate = useInvalidateProposals()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: string }) => post<Proposal>(`/api/proposals/${id}/revise`, { body }),
    onSettled: invalidate,
  })
}
