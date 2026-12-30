"""Future runs: ticks from the trigger expression (pure)."""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .model import Schedule, epoch, iso

log = logging.getLogger("orberad.schedules")

TICKS_MAX = 200  # future ticks per range
DAYS_MAX = 1500  # how far a cron expression is walked
_UNKNOWN_ZONES: set[str] = set()  # schedule ids already logged


def _field(text: str, lo: int, hi: int) -> set[int]:
    """One cron field -> the set of allowed values (`*`, `*/n`, `a-b`, `a-b/n`, lists)."""
    out: set[int] = set()
    for part in text.split(","):
        rng, _, step_text = part.partition("/")
        step = int(step_text) if step_text else 1
        if step < 1:
            raise ValueError("bad step")
        if rng == "*":
            a, b = lo, hi
        elif "-" in rng:
            a, b = (int(x) for x in rng.split("-", 1))
        else:
            a = b = int(rng)
        if a < lo or b > hi or a > b:
            raise ValueError("out of range")
        out |= set(range(a, b + 1, step))
    return out


def parse_expr(expr: str) -> tuple[str, Any] | None:
    """('cron', (min, hour, dom, mon, dow sets, dom set, dow set)) | ('every', seconds) | None.
    `every 2h`, `every 30 min`, `*/15 * * * *`, `0 3 * * *` (dow 0 or 7 = Sunday)."""
    e = str(expr or "").strip().lower()
    m = re.fullmatch(r"every\s+(\d{1,9})\s*(s|sec|m|min|mins|minutes?|h|hr|hours?|d|days?)", e)
    if m:
        n, u = int(m.group(1)), m.group(2)
        unit = 1 if u.startswith("s") else 60 if u.startswith("m") else 0
        unit = unit or (3600 if u.startswith("h") else 86400)
        return ("every", n * unit) if n else None
    f = e.split()
    if len(f) != 5:
        return None
    try:
        mi, h = _field(f[0], 0, 59), _field(f[1], 0, 23)
        dom, mo, dow = _field(f[2], 1, 31), _field(f[3], 1, 12), _field(f[4], 0, 7)
    except ValueError:
        return None
    return ("cron", (mi, h, dom, mo, {d % 7 for d in dow}, f[2] != "*", f[4] != "*"))


def _zone(s: Schedule, default_tz: str) -> ZoneInfo:
    if s.tz:
        try:
            return ZoneInfo(s.tz)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            if s.id not in _UNKNOWN_ZONES:
                _UNKNOWN_ZONES.add(s.id)
                log.warning("schedule %s names a time zone this system does not know", s.id)
    try:
        return ZoneInfo(default_tz)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return ZoneInfo("UTC")


def _cron(spec: tuple, tz: ZoneInfo, lo: float, end: float, limit: int) -> list[float]:
    mi, h, dom, mo, dow, dom_set, dow_set = spec
    out: list[float] = []
    day = datetime.fromtimestamp(lo, tz).replace(hour=0, minute=0, second=0, microsecond=0)
    last = datetime.fromtimestamp(min(end, lo + DAYS_MAX * 86400), tz)
    while day <= last and len(out) < limit:
        d_ok = (day.day in dom) if dom_set else True
        w_ok = ((day.isoweekday() % 7) in dow) if dow_set else True
        day_ok = (d_ok or w_ok) if (dom_set and dow_set) else (d_ok and w_ok)
        if day.month in mo and day_ok:
            for hh in sorted(h):
                for mm in sorted(mi):
                    t = day.replace(hour=hh, minute=mm).timestamp()
                    wall = datetime.fromtimestamp(t, tz)
                    if (wall.hour, wall.minute) != (hh, mm):
                        continue  # a local time the clocks jump over
                    if lo <= t < end and len(out) < limit:
                        out.append(t)
        day = (day + timedelta(days=1)).replace(hour=0, minute=0)
    return sorted(out)


def ticks(
    s: Schedule,
    start: float,
    end: float,
    *,
    now: float,
    default_tz: str,
    limit: int = TICKS_MAX,
) -> list[float]:
    """Epoch seconds of the future runs of `s` inside [start, end): from `expr` (cron in the zone of
    the schedule, or `every N unit` anchored on `next`), at most `limit`. An inactive schedule gives
    []; one without a readable expression gives its `next` when that is inside the window. The
    first tick is never before `now`."""
    if not s.active:
        return []
    spec = parse_expr(s.expr)
    lo = max(float(start), now)
    anchor = epoch(s.next) if s.next else None
    if spec and spec[0] == "every":
        step = spec[1]
        if anchor is None:
            return []
        t = anchor if anchor >= lo else anchor + step * -(-(lo - anchor) // step)
        out: list[float] = []
        while t < end and len(out) < limit:
            out.append(t)
            t += step
        return out
    if spec and spec[0] == "cron":
        return _cron(spec[1], _zone(s, default_tz), lo, end, limit) if lo < end else []
    return [anchor] if anchor is not None and lo <= anchor < end else []


def next_runs(
    schedules: Sequence[Schedule],
    start: float,
    end: float,
    *,
    now: float,
    default_tz: str,
    limit: int = TICKS_MAX,
) -> list[dict]:
    """[{schedule, at}] future ticks of every schedule in [start, end), soonest first (ties by id),
    at most `limit` overall."""
    rows = [
        (at, s.id)
        for s in schedules
        for at in ticks(s, start, end, now=now, default_tz=default_tz, limit=limit)
    ]
    rows.sort()
    return [{"schedule": ident, "at": iso(at)} for at, ident in rows[:limit]]
