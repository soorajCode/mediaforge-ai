"""Single source of the current time so tests can control it."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

_now: Callable[[], datetime] = lambda: datetime.now(UTC)  # noqa: E731


def utcnow() -> datetime:
    return _now()


def set_clock(fn: Callable[[], datetime]) -> None:
    global _now
    _now = fn


def reset_clock() -> None:
    set_clock(lambda: datetime.now(UTC))


def budget_period(at: datetime, tz: str) -> str:
    """Budget periods are calendar months in the owner's timezone (default Asia/Kolkata)."""
    return at.astimezone(ZoneInfo(tz)).strftime("%Y-%m")
