"""The shapes of the bridge areas `schedules` and `switch`, read tolerantly.

Every string comes from another program, so it goes through `plain()` before it leaves the plugin.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

log = logging.getLogger("orberad.schedules")

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$")  # switch and schedule ids
STATUSES = ("ok", "error", "running", "skipped", "off")
ERROR_KINDS = (
    "bad_request",
    "not_found",
    "not_configured",
    "unavailable",
    "unsupported",
    "refused",
)
NOTES_MAX = 5
ROWS_MAX = 1000
# control characters, and the marks that turn the direction of text around
_UNSAFE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]+")


class SchedError(Exception):
    def __init__(self, kind: str, message: str) -> None:
        assert kind in ERROR_KINDS, kind
        super().__init__(message)
        self.kind, self.message = kind, message


def plain(value: Any, n: int) -> str:
    """Control characters become a space; stripped and cut to n. Not a text: ""."""
    if not isinstance(value, str):
        return ""
    return _UNSAFE.sub(" ", value).strip()[:n]


def epoch(text: Any) -> float | None:
    """ISO text (Z or offset) -> epoch seconds, None when unreadable."""
    try:
        found = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
        if found.tzinfo is None:
            found = found.replace(tzinfo=UTC)
        return found.timestamp()
    except (TypeError, ValueError, OverflowError):
        return None


def iso(t: float) -> str:
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _time(value: Any) -> str | None:
    text = plain(value, 40)
    return text if epoch(text) is not None else None


def _status(value: Any) -> str:
    return value if value in STATUSES else "skipped"


def _ident(value: Any) -> str:
    return value if isinstance(value, str) and NAME_RE.fullmatch(value) else ""


@dataclass(frozen=True)
class Switch:
    id: str
    group: str = "Other"
    summary: str = ""
    on: bool = False
    guarded: bool = False  # turning it on needs the name typed


@dataclass(frozen=True)
class LastRun:
    start: str
    end: str | None = None
    status: str = "ok"


@dataclass(frozen=True)
class Schedule:
    id: str
    name: str
    kind: str = ""
    switch: str | None = None  # id of the gating switch
    expr: str = ""  # "<5-field cron>" or "every <n> <unit>" or ""
    human: str = ""
    tz: str = ""  # IANA zone of expr; "" = setting timezone
    next: str | None = None
    active: bool = True
    last: LastRun | None = None


@dataclass(frozen=True)
class Run:
    id: str
    schedule: str
    start: str
    end: str | None = None
    status: str = "ok"
    detail: str = ""
    agents_ref: str = ""  # what agents carry in Card.refs["schedules"]


@dataclass(frozen=True)
class BoardData:
    switches: tuple[Switch, ...]
    schedules: tuple[Schedule, ...]
    notes: tuple[str, ...] = ()
    as_of: str = ""
    stale: dict[str, str] | None = None


@dataclass(frozen=True)
class RunsData:
    runs: tuple[Run, ...]
    truncated: bool = False
    as_of: str = ""
    stale: dict[str, str] | None = None


def switch_from(d: Mapping) -> Switch | None:
    ident = _ident(d.get("id"))
    if not ident:
        return None
    return Switch(
        id=ident,
        group=plain(d.get("group"), 40) or "Other",
        summary=plain(d.get("summary"), 300),
        on=d.get("on") is True,
        guarded=d.get("guarded") is True,
    )


def _last_from(d: Any) -> LastRun | None:
    if not isinstance(d, Mapping) or (start := _time(d.get("start"))) is None:
        return None
    return LastRun(start, _time(d.get("end")), _status(d.get("status")))


def schedule_from(d: Mapping) -> Schedule | None:
    ident = _ident(d.get("id"))
    if not ident:
        return None
    return Schedule(
        id=ident,
        name=plain(d.get("name"), 80) or ident,
        kind=plain(d.get("kind"), 30),
        switch=_ident(d.get("switch")) or None,
        expr=plain(d.get("expr"), 100),
        human=plain(d.get("human"), 80),
        tz=plain(d.get("tz"), 64),
        next=_time(d.get("next")),
        active=d.get("active") is not False,
        last=_last_from(d.get("last")),
    )


def run_from(d: Mapping) -> Run | None:
    ident, schedule = plain(d.get("id"), 80), _ident(d.get("schedule"))
    start = _time(d.get("start"))
    if not (ident and schedule and start):
        return None
    return Run(
        id=ident,
        schedule=schedule,
        start=start,
        end=_time(d.get("end")),
        status=_status(d.get("status")),
        detail=plain(d.get("detail"), 300),
        agents_ref=plain(d.get("agents_ref"), 200) or f"{schedule}:{ident}",
    )


def rows_from(value: Any, make, what: str) -> tuple:
    """The readable rows of a list; how many were dropped is logged as a number."""
    rows = value if isinstance(value, list) else []
    found = tuple(
        row for d in rows[:ROWS_MAX] if isinstance(d, Mapping) and (row := make(d)) is not None
    )
    if len(found) < len(rows):
        log.warning("dropped %d unreadable %s rows", len(rows) - len(found), what)
    return found
