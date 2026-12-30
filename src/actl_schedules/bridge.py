"""The bridge areas `schedules` and `switch` of "your assistant".

The only module that knows the bridge's shapes.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from .model import (
    NOTES_MAX,
    BoardData,
    RunsData,
    SchedError,
    Switch,
    plain,
    rows_from,
    run_from,
    schedule_from,
    switch_from,
)

TTL_BOARD = 60
TTL_RUNS = 60
TTL_RUNS_PAST = 3600  # a window that ended more than a day ago
TTL_FRESH = 1  # a person pressed Refresh: ask again, a failure still serves the old answer
CONTEXT = "schedules"  # names the caller in the bridge's audit line

NOT_OFFERED = "your assistant does not report schedules"
NO_SWITCHING = "your assistant does not offer switching"
UNREACHABLE = "your assistant cannot be reached right now"


def map_error(exc: Exception, verb: str = "") -> SchedError:
    """A client error as ours. The client's own message is never passed on."""
    kind = getattr(exc, "kind", None)
    if kind == "not_found":
        return SchedError("not_found", "no such switch")
    if kind == "unsupported" and verb == "switch.set":
        return SchedError("unsupported", NO_SWITCHING)
    if kind in ("not_configured", "unsupported"):
        return SchedError("not_configured", NOT_OFFERED)
    if kind == "forbidden":
        return SchedError("refused", "your assistant refused this")
    if kind == "usage":
        return SchedError("bad_request", "the assistant refused the request")
    return SchedError("unavailable", UNREACHABLE)


def _stale(envelope: Mapping[str, Any]) -> dict[str, str] | None:
    stale = envelope.get("stale")
    if not isinstance(stale, Mapping):
        return None
    return {key: plain(stale.get(key), 40) for key in ("since", "error")}


class Bridge:
    def __init__(self, client_getter: Callable[[], Any]) -> None:
        self._getter = client_getter

    def state(self) -> str:
        """ "ok", "absent" (not offered) or "unreachable"."""
        client = self._getter()
        if client is None:
            return "absent"
        if client.available("schedules"):
            return "ok"
        status = client.status()
        return "unreachable" if status["configured"] and not status["ok"] else "absent"

    def can_switch(self) -> bool:
        client = self._getter()
        return client is not None and bool(client.supports("switch.set"))

    def _call(self, verb: str, params: dict, **kwargs: Any) -> Mapping[str, Any]:
        client = self._getter()
        if client is None:
            raise SchedError("not_configured", NOT_OFFERED)
        try:
            answer = client.call(verb, params, context_source=CONTEXT, **kwargs)
        except client.Error as error:
            raise map_error(error, verb) from None
        if not isinstance(answer, Mapping):
            raise SchedError("unavailable", UNREACHABLE)
        return answer

    def board(self, *, fresh: bool = False) -> BoardData:
        answer = self._call("schedules.list", {}, ttl=TTL_FRESH if fresh else TTL_BOARD)
        notes = answer.get("notes")
        return BoardData(
            switches=rows_from(answer.get("switches"), switch_from, "switch"),
            schedules=rows_from(answer.get("schedules"), schedule_from, "schedule"),
            notes=tuple(
                text
                for note in (notes if isinstance(notes, list) else [])[:NOTES_MAX]
                if (text := plain(note, 300))
            ),
            as_of=plain(answer.get("as_of"), 40),
            stale=_stale(answer),
        )

    def runs(
        self,
        since: str,
        until: str | None,
        schedule: str | None,
        limit: int,
        *,
        past: bool = False,
    ) -> RunsData:
        params: dict[str, Any] = {"since": since, "limit": limit}
        if until:
            params["until"] = until
        if schedule:
            params["schedule"] = schedule
        answer = self._call("schedules.runs", params, ttl=TTL_RUNS_PAST if past else TTL_RUNS)
        runs = rows_from(answer.get("runs"), run_from, "run")
        return RunsData(
            runs=runs[:limit],
            truncated=answer.get("truncated") is True or len(runs) > limit,
            as_of=plain(answer.get("as_of"), 40),
            stale=_stale(answer),
        )

    def set(self, switch: str, on: bool) -> dict[str, Any]:
        answer = self._call(
            "switch.set", {"id": switch, "on": on}, write=True, invalidate=("schedules",)
        )
        found = answer.get("switch")
        changed = switch_from(found) if isinstance(found, Mapping) else None
        return {
            "switch": changed or Switch(switch, on=on),
            "text": plain(answer.get("text"), 200) or f"{switch} is {'on' if on else 'off'}",
        }
