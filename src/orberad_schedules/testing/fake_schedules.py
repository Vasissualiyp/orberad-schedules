"""The bridge area `schedules` over the made-up data, for the fake program and the stand-in."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from . import data

VERBS = {"list": {"ttl": 60}, "runs": {"ttl": 60}}
NOW_ENV = "ORBERAD_SCHEDULES_FAKE_NOW"  # "real": move the data around the present


def state_dir(state: Path | str | None = None) -> Path:
    return Path(state or os.environ["ORBERAD_FAKE_BRIDGE_STATE"])


def switches_state(state: Path | str | None = None) -> dict[str, bool]:
    try:
        return json.loads((state_dir(state) / "switches.json").read_text("utf-8"))
    except FileNotFoundError:
        return {}


def shift() -> float:
    if os.environ.get(NOW_ENV) != "real":
        return 0.0
    return time.time() // 60 * 60 - data.NOW


def handle(verb: str, request: dict, upload: bytes | None = None, *, state=None) -> dict:
    params = request.get("params") or {}
    if verb == "list":
        return data.board_answer(switches_state(state), shift=shift())
    return data.runs_answer(
        params["since"],
        params.get("until"),
        params.get("schedule"),
        params.get("limit", 100),
        shift=shift(),
    )
