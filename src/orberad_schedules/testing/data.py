"""The made-up data the fakes serve. Its "now" is 2030-06-01T12:00:00Z; `shift` moves every time,
so that browser tests and screenshots can have the data around the real now."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from ..model import Schedule, epoch, iso
from ..ticks import ticks

AS_OF = "2030-06-01T12:00:00+00:00"
NOW = 1_906_545_600.0  # AS_OF as epoch seconds

# id, group, summary, on, guarded
SWITCHES = (
    ("pr-review", "Code", "Start a review agent for new pull requests", False, False),
    ("deploy-staging", "Site", "Deploy the main branch to the staging site", False, True),
    ("rss-fetch", "Reading", "Fetch new articles from the news feeds", True, False),
    ("price-watch", "Shopping", "Check prices on the order list", True, False),
    ("backup-logs", "Backups", "Copy new logs to the backup disk", True, False),
)


def _day(text: str) -> str:
    return f"2030-{text}:00+00:00"


# id, kind, switch, expr, tz, human, next, active, last (start, status)
SCHEDULES = (
    (
        "pr-review",
        "cron",
        "pr-review",
        "30 9 * * 1-5",
        "Europe/Paris",
        "weekdays 09:30",
        _day("06-03T07:30"),
        False,
        (_day("05-31T07:30"), "ok"),
    ),
    (
        "deploy-staging",
        "interval",
        "deploy-staging",
        "every 30 min",
        "",
        "every 30 min",
        None,
        False,
        (_day("05-20T10:00"), "error"),
    ),
    (
        "rss-fetch",
        "interval",
        "rss-fetch",
        "every 15 min",
        "",
        "every 15 min",
        _day("06-01T12:10"),
        True,
        (_day("06-01T11:55"), "ok"),
    ),
    (
        "price-watch",
        "cron",
        "price-watch",
        "0 */3 * * *",
        "UTC",
        "every 3 h",
        _day("06-01T15:00"),
        True,
        (_day("06-01T12:00"), "running"),
    ),
    (
        "backup-logs",
        "cron",
        "backup-logs",
        "15 4 * * *",
        "Europe/Paris",
        "04:15 daily",
        _day("06-02T02:15"),
        True,
        (_day("06-01T02:15"), "error"),
    ),
    (
        "chain-cleanup",
        "chain-step",
        None,
        "",
        "",
        "after backup-logs",
        None,
        True,
        (_day("06-01T02:35"), "skipped"),
    ),
    (
        "timer-sync",
        "timer",
        None,
        "",
        "",
        "hourly timer",
        _day("06-01T13:00"),
        True,
        (_day("06-01T12:00"), "ok"),
    ),
)

HOSTILE = "<b>bold</b>\x07 " + "x" * 400


def _runs() -> list[dict]:
    first = datetime(2030, 6, 1, 10, 10, tzinfo=UTC)
    out = []
    for n in range(8):
        start = first + timedelta(minutes=15 * n)
        end = start + timedelta(seconds=20)
        out.append(_run(f"rf-{n + 1}", "rss-fetch", start.isoformat(), end.isoformat()))
    out += [
        _run("bp-31", "backup-logs", _day("06-01T02:15"), _day("06-01T02:27"), "error"),
        _run("bp-30", "backup-logs", _day("05-31T02:15"), _day("05-31T02:26")),
        _run("pr-17", "pr-review", _day("05-31T07:30"), _day("05-31T07:31")),
        _run("pw-9", "price-watch", _day("06-01T12:00"), None, "running"),
        _run("cc-4", "chain-cleanup", _day("06-01T02:35"), _day("06-01T02:35"), "skipped"),
        _run("x-1", "timer-sync", _day("06-01T11:00"), _day("06-01T11:00")),
    ]
    details = {"bp-31": "disk full on backup volume", "cc-4": "switch off", "x-1": HOSTILE}
    for run in out:
        run["detail"] = details.get(run["id"], "")
    return sorted(out, key=lambda r: r["start"], reverse=True)


def _run(ident: str, schedule: str, start: str, end: str | None, status: str = "ok") -> dict:
    return {
        "id": ident,
        "schedule": schedule,
        "start": start,
        "end": end,
        "status": status,
        "agents_ref": f"{schedule}:{ident}",
    }


def _moved(text: str | None, shift: float) -> str | None:
    return text if not shift or text is None else iso((epoch(text) or 0) + shift)


def board_answer(states: dict[str, bool] | None = None, *, shift: float = 0.0) -> dict:
    """The answer of `schedules.list`; `states` overrides which switches are on."""
    states = states or {}
    switches = [
        {"id": i, "group": g, "summary": s, "on": states.get(i, on), "guarded": guarded}
        for i, g, s, on, guarded in SWITCHES
    ]
    on_now = {s["id"]: s["on"] for s in switches}
    schedules = []
    for ident, kind, switch, expr, tz, human, following, active, last in SCHEDULES:
        row = {
            "id": ident,
            "name": ident,
            "kind": kind,
            "switch": switch,
            "expr": expr,
            "tz": tz,
            "human": human,
            "next": _moved(following, shift),
            "active": on_now[switch] if switch else active,
            "last": {"start": _moved(last[0], shift), "status": last[1]},
        }
        if shift and row["active"] and kind == "cron":  # "04:15 daily" stays at 04:15
            row["next"] = _cron_next(row, NOW + shift)
        elif row["active"] and row["next"] is None and kind == "interval":
            row["next"] = iso(NOW + shift + 1800)
        schedules.append(row)
    return {
        "as_of": _moved(AS_OF, shift),
        "switches": switches,
        "schedules": schedules,
        "notes": [],
    }


def _cron_next(row: dict, now: float) -> str | None:
    probe = Schedule(row["id"], row["id"], expr=row["expr"], tz=row["tz"])
    found = ticks(probe, now, now + 40 * 86400, now=now, default_tz="UTC", limit=1)
    return iso(found[0]) if found else None


def runs_answer(
    since: str,
    until: str | None = None,
    schedule: str | None = None,
    limit: int = 100,
    *,
    shift: float = 0.0,
) -> dict:
    """The answer of `schedules.runs`: newest first."""
    low, high = epoch(since) or 0, epoch(until) if until else None
    found = []
    for run in _runs():
        start = (epoch(run["start"]) or 0) + shift
        if (
            start < low
            or (high is not None and start > high)
            or schedule not in (None, run["schedule"])
        ):
            continue
        moved = {key: _moved(run[key], shift) for key in ("start", "end")}
        found.append({**run, **moved})
    return {"as_of": _moved(AS_OF, shift), "runs": found[:limit], "truncated": len(found) > limit}
