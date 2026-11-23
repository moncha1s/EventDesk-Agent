"""Small helpers shared by the repositories."""

from collections.abc import Callable
from typing import Any

PAGE_SIZE = 1000  # PostgREST's default max_rows


def fetch_all(build: Callable[[], Any]) -> list[dict]:
    """Page through a query. `build` returns a fresh, ordered query builder on each call."""
    rows: list[dict] = []
    while True:
        page = build().range(len(rows), len(rows) + PAGE_SIZE - 1).execute().data
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows
