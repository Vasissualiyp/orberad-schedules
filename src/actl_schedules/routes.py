"""The routes. All need an owner device: switch names and summaries describe the person's life."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from agentctl_core.web.http import HttpError

from .board import Boards, window_from
from .model import NAME_RE, SchedError

STATUS = {
    "bad_request": 400,
    "not_found": 404,
    "not_configured": 409,
    "unavailable": 503,
    "unsupported": 409,
    "refused": 409,
}


def http(error: SchedError) -> HttpError:
    return HttpError(STATUS[error.kind], error.kind, error.message)


class Handlers:
    def __init__(self, boards: Callable[[], Boards]) -> None:
        self._boards = boards

    def _read(self, call: Callable[[Boards], Any]) -> Any:
        try:
            return call(self._boards())
        except SchedError as error:
            if error.kind == "not_configured":
                return {"source": None, "why": error.message}
            raise http(error) from None

    def status(self, req: Any) -> Any:
        return self._read(lambda boards: boards.status())

    def board(self, req: Any) -> Any:
        fresh = req.arg("fresh") == "1"
        return self._read(lambda boards: boards.board(fresh=fresh))

    def runs(self, req: Any) -> Any:
        return self._read(lambda boards: _runs(boards, req))

    def switch(self, req: Any) -> Any:
        body = req.json if isinstance(req.json, dict) else {}
        on, typed = body.get("on"), body.get("typed")
        if body.get("confirm") is not True:
            raise HttpError(400, "bad_request", "confirm: true is required")
        if not isinstance(on, bool):
            raise HttpError(400, "bad_request", "on: true or false is required")
        if typed is not None and not (isinstance(typed, str) and len(typed) <= 100):
            raise HttpError(400, "bad_request", "typed: a text")
        try:
            return self._boards().set(req.params["id"], on, typed=typed, surface="web")
        except SchedError as error:
            raise http(error) from None


def _runs(boards: Boards, req: Any) -> dict:
    now = boards.now()
    since = window_from(req.arg("since"), now, "7d")
    until = window_from(req.arg("until"), now, "0m") if req.arg("until") else None
    schedule = req.arg("schedule") or None
    if schedule and not NAME_RE.fullmatch(schedule):
        raise SchedError("bad_request", "bad schedule name")
    limit = req.arg("limit") or "100"
    if not (limit.isascii() and limit.isdigit() and len(limit) <= 3 and 1 <= int(limit) <= 500):
        raise SchedError("bad_request", "bad limit")
    return boards.runs(since=since, until=until, schedule=schedule, limit=int(limit))
