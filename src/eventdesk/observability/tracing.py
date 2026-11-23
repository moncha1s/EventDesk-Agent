"""Langfuse tracing: one trace per agent run, a generation per model call, a tool span per tool.

Everything here is best-effort. With no Langfuse keys (or any SDK error) the tracer becomes a
no-op and a run never fails because of tracing. All inputs/outputs pass through ``redact``.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from eventdesk.observability.redact import redact

log = logging.getLogger(__name__)


class _NoopObservation:
    def end(self, **_: Any) -> None:
        return None


class RunTracer:
    """No-op tracer. ``LangfuseRunTracer`` overrides the methods."""

    trace_id: str | None = None

    def generation(self, name: str, *, input: Any, model: str,
                   metadata: dict | None = None) -> Any:
        return _NoopObservation()

    def tool(self, name: str, *, input: Any, metadata: dict | None = None) -> Any:
        return _NoopObservation()

    def event(self, name: str, *, input: Any = None, output: Any = None) -> None:
        return None

    def end(self, *, output: Any, metadata: dict | None = None, error: str | None = None) -> None:
        return None


class _LangfuseObservation:
    def __init__(self, obs: Any):
        self._obs = obs

    def end(self, *, output: Any = None, usage: dict[str, int] | None = None,
            metadata: dict | None = None, error: str | None = None) -> None:
        try:
            kwargs: dict[str, Any] = {"output": redact(output)}
            if usage:
                kwargs["usage_details"] = usage
            if metadata:
                kwargs["metadata"] = redact(metadata)
            if error:
                kwargs["level"] = "ERROR"
                kwargs["status_message"] = redact(error)[:500]
            self._obs.update(**kwargs)
            self._obs.end()
        except Exception:  # noqa: BLE001
            log.debug("langfuse observation end failed", exc_info=True)


class LangfuseRunTracer(RunTracer):
    def __init__(self, client: Any, name: str, input: Any, metadata: dict):
        self._client = client
        self._root = client.start_observation(name=name, as_type="agent", input=redact(input),
                                              metadata=redact(metadata))
        self.trace_id = self._root.trace_id

    def generation(self, name: str, *, input: Any, model: str,
                   metadata: dict | None = None) -> Any:
        try:
            return _LangfuseObservation(self._root.start_observation(
                name=name, as_type="generation", input=redact(input), model=model,
                metadata=redact(metadata or {})))
        except Exception:  # noqa: BLE001
            return _NoopObservation()

    def tool(self, name: str, *, input: Any, metadata: dict | None = None) -> Any:
        try:
            return _LangfuseObservation(self._root.start_observation(
                name=name, as_type="tool", input=redact(input), metadata=redact(metadata or {})))
        except Exception:  # noqa: BLE001
            return _NoopObservation()

    def event(self, name: str, *, input: Any = None, output: Any = None) -> None:
        try:
            self._root.start_observation(name=name, as_type="event", input=redact(input),
                                         output=redact(output))
        except Exception:  # noqa: BLE001
            log.debug("langfuse event failed", exc_info=True)

    def end(self, *, output: Any, metadata: dict | None = None, error: str | None = None) -> None:
        try:
            kwargs: dict[str, Any] = {"output": redact(output), "metadata": redact(metadata or {})}
            if error:
                kwargs["level"] = "ERROR"
                kwargs["status_message"] = redact(error)[:500]
            self._root.update(**kwargs)
            self._root.end()
            self._client.flush()
        except Exception:  # noqa: BLE001
            log.debug("langfuse trace end failed", exc_info=True)


def _mask(*, data: Any, **_: Any) -> Any:
    return redact(data)


@lru_cache
def _langfuse_client() -> Any | None:
    from eventdesk.config import get_settings

    settings = get_settings()
    secret = settings.langfuse_secret_key.get_secret_value()
    if not (settings.langfuse_public_key and secret):
        return None
    try:
        from langfuse import Langfuse

        return Langfuse(public_key=settings.langfuse_public_key, secret_key=secret,
                        host=settings.langfuse_host, mask=_mask)
    except Exception:  # noqa: BLE001
        log.warning("Langfuse unavailable; tracing disabled", exc_info=True)
        return None


def start_run_trace(*, enabled: bool, name: str, input: Any, metadata: dict) -> RunTracer:
    """Start a trace for one run. Returns a no-op tracer when disabled or unconfigured."""
    if not enabled:
        return RunTracer()
    try:
        client = _langfuse_client()
        if client is None:
            return RunTracer()
        return LangfuseRunTracer(client, name, input, metadata)
    except Exception:  # noqa: BLE001
        log.warning("Could not start Langfuse trace", exc_info=True)
        return RunTracer()
