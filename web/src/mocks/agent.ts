/**
 * A scripted agent run that emits the SSE events from docs/CONTRACTS.md (including the
 * "As built by WS2" shapes), for mock mode. Tasks mentioning "fault", "timeout" or "calendar"
 * simulate a Calendar timeout with retries and a replan.
 */
import type { AgentStreamEvent, PlanStep, RunStatus, RunStepEntry } from '@/lib/types'
import { attendance, events, proposals, runs, submissions, type MockEvent } from './data'
import { payloadSha256 } from './hash'

const sleep = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const t = setTimeout(resolve, ms)
    signal?.addEventListener('abort', () => {
      clearTimeout(t)
      reject(new DOMException('Aborted', 'AbortError'))
    })
  })

function resolveEvent(task: string): MockEvent | undefined {
  const t = task.toLowerCase()
  const byTitle = [...events].sort((a, b) => b.title.length - a.title.length).find((e) => t.includes(e.title.toLowerCase()))
  if (byTitle) return byTitle
  if (t.includes('yesterday')) return events.find((e) => e.title === 'Alumni Mixer')
  return [...events].filter((e) => new Date(e.starts_at).getTime() < Date.now()).sort((a, b) => b.starts_at.localeCompare(a.starts_at))[0]
}

const fmtDate = (iso: string) => new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'America/New_York' })
const CHANNEL = 'C07EVENTDESK'

type Planned = PlanStep & { tool: string; revision: number }

export async function* mockAgentStream(task: string, signal?: AbortSignal): AsyncGenerator<AgentStreamEvent> {
  const started = Date.now()
  const runId = crypto.randomUUID()
  const trace = `tr_${runId.slice(0, 10)}`
  const t = task.toLowerCase()
  const closeout = /close out|close-out|recap|slack/.test(t)
  const fault = /fault|timeout|calendar/.test(t)
  const ev = resolveEvent(task)
  const taskType = closeout ? 'closeout' : 'attendance_query'

  const p = (id: number, description: string, tool: string, revision = 0): Planned => ({ id, description, tool, status: 'pending', revision })
  const plan: Planned[] = closeout
    ? [
        p(1, 'Find the event', 'list_events'),
        p(2, 'Get the reconciled attendance report', 'get_attendance_report'),
        p(3, 'Collect the event resources', 'get_event_resources'),
        ...(fault ? [p(4, 'Check the calendar for the next event to promote', 'list_calendar_events')] : []),
        p(fault ? 5 : 4, 'Draft a recap and propose a Slack post', 'propose_slack_post'),
      ]
    : [p(1, 'Find the event', 'list_events'), p(2, 'Get the attendance report', 'get_attendance_report')]
  const pub = (steps: Planned[]) => steps.map(({ id, description, status }) => ({ id, description, status }))
  const mark = (tool: string, ok: boolean) => {
    const s = plan.find((x) => x.status === 'pending' && x.tool === tool)
    if (s) s.status = ok ? 'done' : 'failed'
  }
  const steps: RunStepEntry[] = []
  let stepNo = 0

  async function* tool(name: string, input: Record<string, unknown>, summary: string, ms: number, fail?: { error: string; retries: number }): AsyncGenerator<AgentStreamEvent> {
    const step = ++stepNo
    yield { type: 'tool_call', step, tool: name, input }
    await sleep(fail ? ms * (fail.retries + 1) : ms, signal)
    const ok = !fail
    steps.push({ type: 'tool', step, tool: name, input, ok, error: fail?.error ?? null, latency_ms: ms, retries: fail?.retries ?? 0, rejected: false, summary: fail?.error ?? summary })
    yield { type: 'tool_result', step, tool: name, ok, latency_ms: ms, retry: fail?.retries ?? 0, summary: fail?.error ?? summary }
    mark(name, ok)
  }

  function persist(status: RunStatus, output: string, tokens: [number, number], proposalIds: string[]) {
    steps.push({ type: 'final', status, event_id: ev?.id ?? null, attendee_count: null, clarification_question: null, error: null })
    runs.unshift({
      id: runId, task, task_type: taskType, status, plan: plan.map((x) => ({ ...x })), steps, final_output: output,
      model: 'claude-sonnet-5-5', input_tokens: tokens[0], output_tokens: tokens[1], latency_ms: Date.now() - started,
      langfuse_trace_id: trace, created_at: new Date().toISOString(), proposal_ids: proposalIds,
    })
  }

  yield { type: 'run_started', run_id: runId, task_type: taskType }
  await sleep(500, signal)
  yield { type: 'plan', steps: pub(plan) }
  await sleep(400, signal)
  if (!ev) {
    const q = 'I could not find a matching event. Which event do you mean?'
    persist('needs_clarification', q, [1200, 40], [])
    yield { type: 'final', status: 'needs_clarification', output: q, clarification_question: q, input_tokens: 1200, output_tokens: 40, latency_ms: Date.now() - started, langfuse_trace_id: trace }
    return
  }

  const count = attendance.filter((a) => a.event_id === ev.id).length
  const subs = submissions.filter((s) => s.event_id === ev.id)
  const dups = subs.filter((s) => s.profile_id).length - count
  const unresolved = subs.filter((s) => !s.profile_id).length

  yield* tool('list_events', { query: ev.title, limit: 5 }, '1 item(s)', 180)
  yield* tool('get_attendance_report', { event_id: ev.id }, `attendee_count=${count}, submissions=${subs.length}, duplicates=${dups}`, 260)

  if (!closeout) {
    const output = `${ev.title} (${fmtDate(ev.starts_at)}, ${ev.location}) had ${count} attendees from ${subs.length} check-in submissions.`
    plan.forEach((x) => x.status === 'pending' && (x.status = 'done'))
    persist('completed', output, [3100, 120], [])
    yield { type: 'final', status: 'completed', output, event_id: ev.id, attendee_count: count, input_tokens: 3100, output_tokens: 120, latency_ms: Date.now() - started, langfuse_trace_id: trace }
    return
  }

  yield* tool('get_event_resources', { event_id: ev.id }, `${ev.resources.length} item(s)`, 120)

  if (fault) {
    const range = { from: new Date().toISOString(), to: new Date(Date.now() + 14 * 864e5).toISOString() }
    yield* tool('list_calendar_events', range, '', 700, { error: 'timeout: Google Calendar did not respond within 5s', retries: 2 })
    const reason = 'list_calendar_events timed out after 2 retries; drafting the recap without a "next event" line'
    plan.forEach((x) => x.status === 'pending' && (x.status = 'superseded'))
    const revised = [{ ...p(1, 'Draft a recap without the calendar and propose a Slack post', 'propose_slack_post', 1), replan_reason: reason }]
    plan.push(...revised)
    steps.push({ type: 'replan', reason, steps: pub(revised) })
    yield { type: 'replan', reason, steps: pub(revised) }
    await sleep(500, signal)
  }

  const links = ev.resources.map((r) => `${r.label}: ${r.url}`).join('\n')
  const body = `Thanks to the ${count} members who came out to *${ev.title}* on ${fmtDate(ev.starts_at)} at ${ev.location}!${links ? `\n\n${links}` : ''}\n\nSee you at the next one.`
  const payload_sha256 = await payloadSha256('slack_post', CHANNEL, body)
  const proposal_id = crypto.randomUUID()
  proposals.unshift({ id: proposal_id, run_id: runId, event_id: ev.id, kind: 'slack_post', channel_id: CHANNEL, body, payload_sha256, status: 'pending', approved_by: null, approved_at: null, created_at: new Date().toISOString(), delivery: null })
  yield* tool('propose_slack_post', { event_id: ev.id, body }, `status=pending, proposal_id=${proposal_id}`, 300)
  yield { type: 'proposal', proposal_id, channel_id: CHANNEL, body, payload_sha256, event_id: ev.id, status: 'pending' }
  await sleep(600, signal)

  const status: RunStatus = fault ? 'partial' : 'completed'
  const output = `${ev.title} (${fmtDate(ev.starts_at)}, ${ev.location}) had ${count} attendees from ${subs.length} submissions (${dups} duplicate scans, ${unresolved} unresolved). I drafted a Slack recap${ev.resources.length ? ' with the event resources' : ''}; it is waiting for your approval.${fault ? ' Google Calendar timed out, so the recap does not mention the next event.' : ''}`
  if (!fault) plan.forEach((x) => x.status === 'pending' && (x.status = 'done'))
  persist(status, output, [6200, 430], [proposal_id])
  yield { type: 'final', status, output, event_id: ev.id, attendee_count: count, proposal_id, input_tokens: 6200, output_tokens: 430, latency_ms: Date.now() - started, langfuse_trace_id: trace }
}
