"""Task classification -> task_type, decided before any tool is exposed (F6).

Deterministic keyword rules rather than a model call, because:

* it runs on the officer's task text only, before any tool output exists, so injected text in
  event descriptions or member names can never widen the allowlist;
* it is free, adds no latency, and is reproducible across eval repeats;
* a miss is safe: an unrecognised task falls to ``general`` (read-only tools), so the worst case
  is a narrower toolset and a clarification/partial answer, never an unexpected write tool.

Order matters: a close-out ("close out ... and draft a Slack recap") also mentions attendance, so
it is checked first.
"""

from __future__ import annotations

import re

TASK_TYPES = ("closeout", "attendance_query", "schedule_query", "general")

_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("closeout", re.compile(
        r"\b(close[\s-]?out|wrap[\s-]?up|recap|slack|announce(ment)?|post (a|an|the)?\s*"
        r"(message|update|summary)|draft (a|an|the)?\s*(post|message|recap|summary)|"
        r"thank[- ]you (post|message|note))\b", re.I)),
    ("schedule_query", re.compile(
        r"\b(upcoming|calendar|schedule[ds]?|coming up|next (week|month|event|meeting)|"
        r"this (week|weekend)|what'?s on|when is|planned)\b", re.I)),
    ("attendance_query", re.compile(
        r"\b(attend(ance|ed|ees?|ing)?|how many|turn[\s-]?out|showed up|who came|"
        r"check(ed)?[\s-]?in|members?|history|streak|participat\w*|head ?count|count)\b", re.I)),
]


def classify_task(task: str) -> str:
    text = task or ""
    for task_type, pattern in _RULES:
        if pattern.search(text):
            return task_type
    return "general"
