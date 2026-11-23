/** TypeScript mirror of the schemas in docs/CONTRACTS.md (Pydantic models in api/schemas.py). */

export type Role = 'member' | 'officer'

export interface Profile {
  id: string
  full_name: string
  email: string
  role: Role
}

export interface Resource {
  label: string
  url: string
}

export type EventStatus = 'scheduled' | 'completed' | 'cancelled'

export interface Event {
  id: string
  title: string
  description: string | null
  location: string | null
  starts_at: string
  ends_at: string
  checkin_opens_at: string
  checkin_closes_at: string
  status: EventStatus
  resources: Resource[]
  checkin_url: string
  attendee_count: number
}

export interface EventCreate {
  title: string
  description?: string
  location?: string
  starts_at: string
  ends_at: string
  checkin_opens_at?: string
  checkin_closes_at?: string
  resources?: Resource[]
}

export interface Attendee {
  profile_id: string
  full_name: string
  first_checked_in_at: string
}

export interface EventDetail extends Event {
  attendees: Attendee[]
  submissions: number
  duplicates: number
  unresolved: number
}

export type CheckinWindow = 'open' | 'not_yet_open' | 'closed'

export interface CheckinInfo {
  event_title: string
  starts_at: string
  location: string | null
  window: CheckinWindow
}

export interface CheckinResult {
  status: 'checked_in' | 'already_checked_in'
  event_title: string
  checked_in_at: string
}

export interface MemberSummary {
  id: string
  full_name: string
  email: string
  events_attended: number
  last_attended_at: string | null
}

export interface HistoryEntry {
  event_id: string
  title: string
  starts_at: string
  checked_in_at: string
}

export interface AttendanceHistory {
  profile: Profile
  events: HistoryEntry[]
}

export interface DashboardSummary {
  events_this_month: number
  unique_attendees_this_month: number
  /** 0..1 */
  repeat_attendee_rate: number
  pending_approvals: number
  attendance_by_month: { month: string; attendees: number }[]
}

export interface CalendarEvent {
  id: string
  title: string
  starts_at: string
  ends_at: string
  location: string
  description: string
  html_link: string | null
}

export type ProposalStatus = 'pending' | 'approved' | 'rejected' | 'sent' | 'failed' | 'unknown'

export interface Delivery {
  status: 'sent' | 'failed' | 'unknown'
  provider_ref: string | null
  error: string | null
}

export interface Proposal {
  id: string
  run_id: string | null
  event_id: string | null
  kind: 'slack_post'
  channel_id: string
  body: string
  payload_sha256: string
  status: ProposalStatus
  approved_by: string | null
  approved_at: string | null
  created_at: string
  delivery: Delivery | null
}

/** Backend plan statuses (CONTRACTS "As built by WS2"); the UI also uses in_progress while streaming. */
export type PlanStepStatus = 'pending' | 'in_progress' | 'done' | 'failed' | 'superseded'

export interface PlanStep {
  id: number
  description: string
  status: PlanStepStatus | string
  /** Persisted runs only: the tool this step expects to call. */
  tool?: string | null
  /** 0 for the first plan; each replan increments it. Persisted runs only. */
  revision?: number
  /** Set on the first step of a replanned revision. */
  replan_reason?: string
}

/** One entry of AgentRun.steps (CONTRACTS "As built by WS2"). */
export type RunStepEntry =
  | {
      type: 'tool'
      step: number
      tool: string
      input: Record<string, unknown>
      ok: boolean
      error: string | null
      latency_ms: number
      retries: number
      rejected: boolean
      summary: string
    }
  | { type: 'replan'; reason: string; steps: PlanStep[] }
  | { type: 'limit'; reason: string }
  | {
      type: 'final'
      status: RunStatus
      event_id?: string | null
      attendee_count?: number | null
      clarification_question?: string | null
      error?: string | null
    }

export type RunStatus = 'running' | 'completed' | 'partial' | 'needs_clarification' | 'failed'
export type TaskType = 'closeout' | 'attendance_query' | 'schedule_query' | 'general'

export interface AgentRun {
  id: string
  task: string
  task_type: TaskType | string | null
  status: RunStatus
  plan: PlanStep[]
  steps: RunStepEntry[]
  final_output: string | null
  model: string | null
  input_tokens: number | null
  output_tokens: number | null
  latency_ms: number | null
  langfuse_trace_id: string | null
  created_at: string
  proposal_ids: string[]
}

/** Events on the SSE stream from POST /api/agent/runs. */
export type AgentStreamEvent =
  | { type: 'run_started'; run_id: string; task_type: string }
  | { type: 'plan'; steps: PlanStep[] }
  | { type: 'tool_call'; step: number; tool: string; input: Record<string, unknown> }
  | {
      type: 'tool_result'
      step: number
      tool: string
      ok: boolean
      latency_ms: number
      retry: number
      summary?: string
      error?: string
    }
  | { type: 'replan'; reason: string; steps: PlanStep[] }
  | {
      type: 'proposal'
      proposal_id: string
      channel_id: string
      body: string
      payload_sha256: string
      event_id?: string | null
      status?: ProposalStatus
    }
  | {
      type: 'final'
      status: RunStatus
      output: string
      input_tokens?: number
      output_tokens?: number
      latency_ms?: number
      langfuse_trace_id?: string | null
      event_id?: string | null
      attendee_count?: number | null
      clarification_question?: string | null
      proposal_id?: string | null
    }
  | { type: 'error'; message: string }
