/**
 * Folds the agent SSE stream (or a persisted AgentRun) into one view model for the console.
 * Shapes follow docs/CONTRACTS.md, including the "As built by WS2" additions.
 */
import type { AgentRun, AgentStreamEvent, PlanStep, ProposalStatus, RunStatus } from './types'

export interface StepView {
  step: number
  tool: string
  input: Record<string, unknown>
  status: 'running' | 'ok' | 'error'
  latency_ms?: number
  retry: number
  rejected?: boolean
  summary?: string
  error?: string
}

export type TimelineItem =
  | { kind: 'step'; key: string; step: StepView }
  | { kind: 'replan'; key: string; reason: string }
  | { kind: 'limit'; key: string; reason: string }

export interface PlanItem extends PlanStep {
  key: string
  revision: number
}

export interface ProposalDraft {
  proposal_id: string
  channel_id: string
  body: string
  payload_sha256: string
  status: ProposalStatus
}

export interface RunFinal {
  status: RunStatus
  output: string
  input_tokens?: number | null
  output_tokens?: number | null
  latency_ms?: number | null
  langfuse_trace_id?: string | null
  clarification_question?: string | null
  attendee_count?: number | null
}

export interface RunView {
  task: string
  runId?: string
  taskType?: string
  phase: 'streaming' | 'done' | 'error'
  /** Every plan revision; replaced steps keep status "superseded". */
  plan: PlanItem[]
  timeline: TimelineItem[]
  proposals: ProposalDraft[]
  /** IDs only, for persisted runs whose proposal bodies must be fetched. */
  proposalIds: string[]
  /** Which plan item each tool step is credited to (stream only). */
  stepToPlan: Record<number, string>
  final?: RunFinal
  error?: string
}

export const initialRun = (task: string): RunView => ({
  task,
  phase: 'streaming',
  plan: [],
  timeline: [],
  proposals: [],
  proposalIds: [],
  stepToPlan: {},
})

const OPEN = ['pending', 'in_progress']
const latestRevision = (plan: PlanItem[]) => plan.reduce((m, p) => Math.max(m, p.revision), 0)
const toItems = (steps: PlanStep[], revision: number, reason?: string): PlanItem[] =>
  steps.map((s, i) => ({
    ...s,
    revision: s.revision ?? revision,
    key: `r${s.revision ?? revision}-${s.id}`,
    replan_reason: s.replan_reason ?? (i === 0 ? reason : undefined),
  }))

/**
 * The SSE plan has no per-step status events, so progress is inferred like the backend's
 * _mark_plan: the first open step of the latest revision whose tool matches, else the first open step.
 */
function pickPlanItem(plan: PlanItem[], tool: string): string | undefined {
  const rev = latestRevision(plan)
  const open = plan.filter((p) => p.revision === rev && OPEN.includes(p.status))
  return (open.find((p) => p.tool === tool) ?? open.find((p) => p.status === 'pending') ?? open[0])?.key
}

const setStatus = (plan: PlanItem[], key: string | undefined, status: string) =>
  key ? plan.map((p) => (p.key === key ? { ...p, status } : p)) : plan

export function reduceRun(state: RunView, ev: AgentStreamEvent): RunView {
  switch (ev.type) {
    case 'run_started':
      return { ...state, runId: ev.run_id, taskType: ev.task_type }
    case 'plan':
      return { ...state, plan: toItems(ev.steps, 0) }
    case 'replan': {
      const rev = latestRevision(state.plan) + 1
      const old = state.plan.map((p) => (OPEN.includes(p.status) ? { ...p, status: 'superseded' } : p))
      return {
        ...state,
        plan: [...old, ...toItems(ev.steps, rev, ev.reason)],
        timeline: [...state.timeline, { kind: 'replan', key: `replan-${state.timeline.length}`, reason: ev.reason }],
      }
    }
    case 'tool_call': {
      const target = pickPlanItem(state.plan, ev.tool)
      const step: StepView = { step: ev.step, tool: ev.tool, input: ev.input ?? {}, status: 'running', retry: 0 }
      return {
        ...state,
        plan: setStatus(state.plan, target, 'in_progress'),
        stepToPlan: target ? { ...state.stepToPlan, [ev.step]: target } : state.stepToPlan,
        timeline: [...state.timeline, { kind: 'step', key: `step-${state.timeline.length}`, step }],
      }
    }
    case 'tool_result': {
      const idx = state.timeline.findLastIndex((t) => t.kind === 'step' && t.step.step === ev.step && t.step.tool === ev.tool)
      const timeline = [...state.timeline]
      const patch: Partial<StepView> = {
        status: ev.ok ? 'ok' : 'error',
        latency_ms: ev.latency_ms,
        retry: ev.retry ?? 0,
        summary: ev.ok ? ev.summary : undefined,
        // The backend puts the error text in summary when ok is false.
        error: ev.ok ? undefined : (ev.error ?? ev.summary ?? 'Tool error'),
      }
      if (idx >= 0) {
        const item = timeline[idx] as Extract<TimelineItem, { kind: 'step' }>
        timeline[idx] = { ...item, step: { ...item.step, ...patch } }
      } else {
        timeline.push({ kind: 'step', key: `step-${timeline.length}`, step: { step: ev.step, tool: ev.tool, input: {}, retry: 0, ...patch } as StepView })
      }
      return { ...state, timeline, plan: setStatus(state.plan, state.stepToPlan[ev.step], ev.ok ? 'done' : 'failed') }
    }
    case 'proposal':
      return {
        ...state,
        proposals: [
          ...state.proposals,
          { proposal_id: ev.proposal_id, channel_id: ev.channel_id, body: ev.body, payload_sha256: ev.payload_sha256, status: ev.status ?? 'pending' },
        ],
      }
    case 'final': {
      const rev = latestRevision(state.plan)
      const plan =
        ev.status === 'completed'
          ? state.plan.map((p) => (p.revision === rev && OPEN.includes(p.status) ? { ...p, status: 'done' } : p))
          : state.plan.map((p) => (p.status === 'in_progress' ? { ...p, status: 'pending' } : p))
      return { ...state, phase: 'done', plan, final: ev }
    }
    case 'error':
      // The backend sends "error" and then still sends "final"; keep streaming until the stream ends.
      return { ...state, error: ev.message }
    default:
      return state
  }
}

/** Builds the same view from a persisted run (GET /api/agent/runs/{id}). */
export function runToView(run: AgentRun): RunView {
  const timeline: TimelineItem[] = []
  let finalEntry: Extract<AgentRun['steps'][number], { type: 'final' }> | undefined
  ;(run.steps ?? []).forEach((s, i) => {
    // Tolerate older rows without a type: treat them as tool steps.
    const type = (s as { type?: string }).type ?? 'tool'
    if (type === 'tool') {
      const t = s as Extract<AgentRun['steps'][number], { type: 'tool' }>
      timeline.push({
        kind: 'step',
        key: `step-${i}`,
        step: {
          step: t.step,
          tool: t.tool,
          input: t.input ?? {},
          status: t.ok === false ? 'error' : 'ok',
          latency_ms: t.latency_ms,
          retry: t.retries ?? 0,
          rejected: t.rejected,
          summary: t.ok === false ? undefined : t.summary,
          error: t.ok === false ? (t.error ?? t.summary ?? 'Tool error') : undefined,
        },
      })
    } else if (type === 'replan') {
      timeline.push({ kind: 'replan', key: `replan-${i}`, reason: (s as { reason: string }).reason })
    } else if (type === 'limit') {
      timeline.push({ kind: 'limit', key: `limit-${i}`, reason: (s as { reason: string }).reason })
    } else if (type === 'final') {
      finalEntry = s as typeof finalEntry
    }
  })
  return {
    task: run.task,
    runId: run.id,
    taskType: run.task_type ?? undefined,
    phase: run.status === 'running' ? 'streaming' : 'done',
    plan: toItems(run.plan ?? [], 0),
    timeline,
    proposals: [],
    proposalIds: run.proposal_ids ?? [],
    stepToPlan: {},
    error: finalEntry?.error ?? undefined,
    final:
      run.status === 'running'
        ? undefined
        : {
            status: run.status,
            output: run.final_output ?? '',
            input_tokens: run.input_tokens,
            output_tokens: run.output_tokens,
            latency_ms: run.latency_ms,
            langfuse_trace_id: run.langfuse_trace_id,
            clarification_question: finalEntry?.clarification_question,
            attendee_count: finalEntry?.attendee_count,
          },
  }
}
