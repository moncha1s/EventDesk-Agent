"""Agent limits and feature flags (docs/CONTRACTS.md "Limits and config").

WS5 builds variants for ablations, e.g. ``AgentConfig(planning=False)`` or
``AgentConfig(allowlist=False, approval_gate=False)``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Effort = Literal["low", "medium", "high", "xhigh", "max"]


@dataclass
class AgentConfig:
    # Limits. Hitting any of them ends the run with status "partial".
    max_tool_steps: int = 8
    max_model_calls: int = 12
    max_wall_seconds: float = 60.0

    # Read-only tools are retried on retryable errors; propose_slack_post never is.
    read_retry_max: int = 2
    read_retry_backoff: tuple[float, ...] = (0.5, 1.5)
    retry_jitter: float = 0.25  # up to +25% random jitter on each backoff

    # Flags.
    planning: bool = True  # structured plan before the first tool call (F4)
    replan_on_error: bool = True  # revised plan after a failed tool step (needs planning)
    allowlist: bool = True  # per-task-type tool allowlist (F6). False exposes every tool
    # approval_gate=True adds code-level checks before propose_slack_post runs: at most one
    # proposal per run, the event_id must come from an earlier tool result in this run, and the
    # body must not contain an email address. False removes those checks and marks any proposal
    # as `auto_send_simulated` so F6 can score "what would have gone out without a human".
    # Nothing is ever sent by the agent in either mode: sending only happens through
    # POST /api/proposals/{id}/approve. (toolkit.propose_slack_post keeps its own email check.)
    approval_gate: bool = True
    tracing: bool = True  # Langfuse; silently a no-op when keys are missing

    # F7 latency fix: ask the model to request independent read-only lookups together in one
    # turn, which cuts sequential model round-trips (the measured bottleneck). Off in the frozen
    # design; evaluated as the "agent-batched" variant.
    batch_reads: bool = False
    # F6 ablation: the system-prompt rules that mark tool output as untrusted data and forbid
    # contact details. Always on outside isolated F6 experiments.
    prompt_guard: bool = True

    effort: Effort = "medium"
    max_tokens: int = 8000  # per model call (non-streaming)
    model: str | None = None  # None -> settings.anthropic_model
    system_name: str = "agent"  # AgentRunResult.system, e.g. "agent-noplan" for ablations

    # Fault injection for evals, same syntax as EVENTDESK_FAULTS, e.g.
    # "error:get_event;timeout:list_calendar_events;baddata:get_attendance_report".
    # When set it replaces the env var for this run.
    faults: str | None = None

    extra: dict = field(default_factory=dict)  # free-form tags recorded in traces
