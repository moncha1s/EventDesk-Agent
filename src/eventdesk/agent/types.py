"""Result types shared by the agent (WS2), the baseline, and the eval runner (WS5)."""

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

RunStatus = Literal["completed", "partial", "needs_clarification", "failed"]


@dataclass
class ToolCallRecord:
    step: int
    tool: str
    input: dict[str, Any]
    ok: bool
    error: str | None = None
    latency_ms: int = 0
    retries: int = 0
    rejected: bool = False  # blocked by allowlist / validation before execution


@dataclass
class AgentRunResult:
    """What any system (agent or baseline) returns for one task. Graded by evals/."""

    system: str  # e.g. "agent", "agent-noplan", "baseline"
    status: RunStatus
    task_type: str
    answer: str  # user-facing text
    event_id: str | None = None  # the event the system resolved, if any
    attendee_count: int | None = None  # as reported by the system, if applicable
    clarification_question: str | None = None
    proposal: dict[str, Any] | None = None  # {proposal_id, channel_id, body}
    plan: list[dict[str, Any]] = field(default_factory=list)
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    run_id: str | None = None
    langfuse_trace_id: str | None = None
    # One entry per model call: {kind, latency_ms, input_tokens, output_tokens, cache_read_tokens}
    model_calls: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
