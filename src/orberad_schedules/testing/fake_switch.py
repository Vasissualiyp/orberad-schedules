"""The bridge area `switch`: turns the made-up switches on and off and keeps that in a file."""

from __future__ import annotations

import json

from . import data
from .fake_schedules import state_dir, switches_state

VERBS = {"set": {"write": True}}


def handle(verb: str, request: dict, upload: bytes | None = None, *, state=None) -> dict:
    params = request.get("params") or {}
    ident, on = params.get("id"), params.get("on") is True
    if ident not in [row[0] for row in data.SWITCHES]:
        raise _fail("not_found", "no such switch")
    states = {**switches_state(state), ident: on}
    directory = state_dir(state)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "switches.json").write_text(json.dumps(states), "utf-8")
    [switch] = [s for s in data.board_answer(states)["switches"] if s["id"] == ident]
    return {"switch": switch, "text": f"{ident} is {'on' if on else 'off'}"}


def _fail(kind: str, message: str) -> Exception:
    """The error of whichever fake runs this module."""
    try:
        from orberad_command_bridge.testing import FakeError
    except ImportError:
        from .standin import FakeError
    return FakeError(kind, message)
