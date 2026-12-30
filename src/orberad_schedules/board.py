"""The service `schedules.board` 1.0: the board, the runs, the agents they started, the switches."""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Mapping
from dataclasses import asdict
from typing import Any

from .bridge import NOT_OFFERED, UNREACHABLE, Bridge
from .model import NAME_RE, BoardData, SchedError, epoch, iso
from .ticks import next_runs

REF = "schedules"  # the namespace of Card.refs
TYPE_NAME = "type the switch name to turn it on"
AGENTS_PER_SCHEDULE = 20
RUNS_WINDOW_S = 7 * 86400
EVENT = "schedules.changed"


def agents_by_schedule(cards: list[Any], schedules: list[str]) -> dict[str, list[str]]:
    """{schedule id: [ref]} of the main agents whose ref starts with "<schedule id>:", newest first.
    Ids may hold ":" themselves, so the longest id that fits wins."""
    longest = sorted(schedules, key=len, reverse=True)
    out: dict[str, list[str]] = {}
    for card in sorted(cards, key=lambda c: str(c.state_since or ""), reverse=True):
        value = (card.refs or {}).get(REF, "")
        if not value or card.sub:
            continue
        found = next((s for s in longest if value.startswith(f"{s}:")), None)
        if found and len(out.setdefault(found, [])) < AGENTS_PER_SCHEDULE:
            out[found].append(card.ref)
    return out


class Boards:
    def __init__(
        self,
        *,
        bridge: Bridge,
        backend: Callable[[], Any],
        settings: Callable[[], Mapping],
        clock: Any,
        journal: Callable[[str, dict], None],
    ) -> None:
        self._bridge, self._backend, self._settings = bridge, backend, settings
        self._clock, self._journal = clock, journal

    def now(self) -> float:
        return self._clock.now()

    def _cards(self) -> list[Any]:
        backend = self._backend()
        return [] if backend is None else list(backend.fleet(all=False).cards)

    def status(self) -> dict:
        state = self._bridge.state()
        if state == "absent":
            return {"source": None, "why": NOT_OFFERED, "can_switch": False}
        out = {"source": "bridge", "can_switch": self._bridge.can_switch()}
        return {**out, "why": UNREACHABLE} if state == "unreachable" else out

    def board(self, *, fresh: bool = False) -> dict:
        data = self._bridge.board(fresh=fresh)
        ids = [s.id for s in data.schedules]
        out = {
            "as_of": data.as_of,
            "notes": list(data.notes),
            "switches": [asdict(s) for s in data.switches],
            "schedules": [asdict(s) for s in data.schedules],
            "agents": agents_by_schedule(self._cards(), ids),
            "can_switch": self._bridge.can_switch(),
            # the zone of schedules that name none, so that a page can say which zone a time is in
            "timezone": self._settings()["timezone"],
        }
        if data.stale:
            out["stale"] = data.stale
        return out

    def runs(
        self,
        *,
        since: float,
        until: float | None,
        schedule: str | None,
        limit: int = 100,
    ) -> dict:
        if schedule is not None and not NAME_RE.fullmatch(schedule):
            raise SchedError("bad_request", "bad schedule name")
        now = self.now()
        past_until = until if until is not None and until <= now else None
        data = self._bridge.runs(
            # whole minutes, so that the bridge's cache can answer twice
            iso(since // 60 * 60),
            None if past_until is None else iso(past_until),
            schedule,
            limit,
            past=past_until is not None and past_until < now - 86400,
        )
        agents: dict[str, list[str]] = {}
        for card in self._cards():
            if value := (card.refs or {}).get(REF):
                agents.setdefault(value, []).append(card.ref)
        out: dict[str, Any] = {
            "as_of": data.as_of,
            "runs": [{**asdict(r), "agents": agents.get(r.agents_ref, [])} for r in data.runs],
            "truncated": data.truncated,
        }
        if data.stale:
            out["stale"] = data.stale
        if past_until is None:  # the window reaches the future
            end = until if until is not None else now + RUNS_WINDOW_S
            out["next_runs"] = self._next_runs(max(now, since), end, schedule)
        return out

    def _next_runs(self, start: float, end: float, schedule: str | None) -> list[dict]:
        try:
            data: BoardData = self._bridge.board()
        except SchedError:
            return []
        wanted = [s for s in data.schedules if schedule in (None, s.id)]
        zone = self._settings()["timezone"]
        return next_runs(wanted, start, end, now=self.now(), default_tz=zone)

    def set(self, switch: str, on: bool, *, typed: str | None, surface: str = "") -> dict:
        """Turn a switch, for an act of a person. `surface` ("web", "cli") goes into the journal
        event, so that a change from the command line leaves a trace too."""
        if not NAME_RE.fullmatch(switch):
            raise SchedError("bad_request", "bad switch name")
        data = self._bridge.board(fresh=True)
        found = next((s for s in data.switches if s.id == switch), None)
        if found is None:
            raise SchedError("not_found", "no such switch")
        if on and found.guarded and (typed or "").strip() != switch:
            raise SchedError("bad_request", TYPE_NAME)
        done = self._bridge.set(switch, on)
        event: dict[str, Any] = {"switch": switch, "on": on}
        if surface in ("web", "cli"):
            event["surface"] = surface
        self._journal(EVENT, event)
        return {"switch": asdict(done["switch"]), "text": done["text"]}

    def names(self) -> dict[str, str]:
        """Display names by agent ref and by schedule id, for text output."""
        found = {c.ref: c.name or c.title or c.sid for c in self._cards()}
        with contextlib.suppress(SchedError):
            found |= {s.id: s.name for s in self._bridge.board().schedules}
        return found

    def name_of(self, schedule: str) -> str:
        """The display name of a schedule, its id when the board does not say."""
        try:
            data = self._bridge.board()
        except SchedError:
            return schedule
        return next((s.name for s in data.schedules if s.id == schedule), schedule)


def window_from(text: str | None, now: float, default: str) -> float:
    """ "1h" / "2d" (that long ago) or an ISO time -> epoch seconds."""
    value = text or default
    units = {"m": 60, "h": 3600, "d": 86400}
    number = value[:-1]
    if value[-1:] in units and number.isascii() and number.isdigit() and len(number) <= 5:
        return now - int(number) * units[value[-1]]
    found = epoch(value)
    if found is None:
        raise SchedError("bad_request", "not a time")
    return found
