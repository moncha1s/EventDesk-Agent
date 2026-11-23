"""Scripted fake Anthropic client for agent tests (no network)."""

from __future__ import annotations

import copy
import json
from types import SimpleNamespace
from typing import Any


def text(obj: Any) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=obj if isinstance(obj, str) else json.dumps(obj))


def tool_use(name: str, inp: dict, id: str | None = None) -> SimpleNamespace:
    tool_use.n = getattr(tool_use, "n", 0) + 1
    return SimpleNamespace(type="tool_use", id=id or f"toolu_{tool_use.n}", name=name, input=inp)


def response(*blocks: Any, stop: str | None = None, details: Any = None) -> SimpleNamespace:
    if stop is None:
        stop = "tool_use" if any(b.type == "tool_use" for b in blocks) else "end_turn"
    return SimpleNamespace(content=list(blocks), stop_reason=stop, stop_details=details,
                           usage=SimpleNamespace(input_tokens=100, output_tokens=20,
                                                 cache_read_input_tokens=0,
                                                 cache_creation_input_tokens=0))


def plan(*descs: tuple[str, str | None]) -> SimpleNamespace:
    return response(text({"steps": [{"description": d, "tool": t} for d, t in descs]}))


def final(status="completed", answer="done", event_id=None, attendee_count=None,
          question=None) -> SimpleNamespace:
    return response(text({"status": status, "answer": answer, "event_id": event_id,
                          "attendee_count": attendee_count, "clarification_question": question}))


class ScriptedClient:
    """``client.messages.create`` returns the scripted responses in order and records kwargs."""

    def __init__(self, *responses: Any, repeat_last: bool = False):
        self.responses = list(responses)
        self.repeat_last = repeat_last
        self.calls: list[dict] = []
        self.messages = self

    def create(self, **kwargs: Any) -> Any:
        snap = dict(kwargs)
        snap["messages"] = copy.copy(kwargs["messages"])
        self.calls.append(snap)
        if not self.responses:
            raise AssertionError("ScriptedClient ran out of responses")
        item = self.responses[0] if (self.repeat_last and len(self.responses) == 1) \
            else self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item() if callable(item) else item
