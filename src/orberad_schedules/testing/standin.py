"""An in-process stand-in for the service `command-bridge.client` 1.0, over the two fake areas.

For tests and screenshots without the bridge plugin. Freshness is not emulated: every call reaches
the fake, and a failed call with a `ttl` serves the last good answer as stale.
ORBERAD_CONTRIB entry: `orberad_schedules.testing.standin:STANDIN`. In its state directory it writes
`calls.jsonl` and reads `modes.json` ({verb or "*": "ok" | "fail:<kind>" | "slow:<seconds>"}).
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from . import fake_schedules, fake_switch

STATE_ENV = "ORBERAD_SCHEDULES_STANDIN_STATE"
AREAS_ENV = "ORBERAD_SCHEDULES_STANDIN_AREAS"  # default "schedules,switch"
AREAS = {"schedules": fake_schedules, "switch": fake_switch}
_NO_STALE = ("forbidden", "not_found", "usage", "unsupported")


class FakeError(Exception):
    """What a fake area raises for an error answer."""

    def __init__(self, kind: str, message: str = "") -> None:
        super().__init__(message)
        self.kind, self.message = kind, message


class Error(Exception):
    """The shape of the bridge's client error."""

    def __init__(self, kind: str, message: str = "", *, stale: dict | None = None) -> None:
        super().__init__(message)
        self.kind, self.message, self.stale = kind, message, stale


class StandinClient:
    Error = Error

    def __init__(self, state_dir: Path | str | None = None) -> None:
        self._state = Path(state_dir) if state_dir else None
        self._modes: dict[str, str] = {}
        self._hidden: set[str] = set()
        self._cache: dict[str, tuple[str, dict]] = {}
        self.calls: list[tuple[str, dict, dict]] = []  # (verb, params, keyword arguments)

    @property
    def state_dir(self) -> Path:
        if self._state is None:
            self._state = Path(os.environ.get(STATE_ENV) or tempfile.mkdtemp())
        return self._state

    def mode(self, verb: str, mode: str) -> None:
        """`ok`, `fail:<kind>` or `slow:<seconds>`; the verb "*" means every verb."""
        self._modes[verb] = mode

    def hide(self, *verbs: str) -> None:
        """Verbs or areas that `describe` no longer lists."""
        self._hidden.update(verbs)

    def _modes_now(self) -> dict[str, str]:
        try:
            found = json.loads((self.state_dir / "modes.json").read_text("utf-8"))
        except (FileNotFoundError, ValueError):
            found = {}
        return {**self._modes, **found}

    def _apply_mode(self, verb: str) -> None:
        modes = self._modes_now()
        kind, _, arg = modes.get(verb, modes.get("*", "ok")).partition(":")
        if kind == "fail":
            raise Error(arg, f"stand-in failure: {arg}")
        if kind == "slow":
            time.sleep(float(arg))

    def _log(self, verb: str, params: dict) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        with open(self.state_dir / "calls.jsonl", "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"verb": verb, "params": params}) + "\n")

    def _run(self, verb: str, params: dict, write: bool) -> dict:
        area, _, name = verb.partition(".")
        if verb not in self.describe()["verbs"]:
            raise Error("unsupported", "not offered")
        self._apply_mode(verb)
        if write != bool(AREAS[area].VERBS[name].get("write")):
            raise Error("usage", "write flag does not fit the verb")
        try:
            return AREAS[area].handle(name, {"params": params}, None, state=self.state_dir)
        except FakeError as error:
            raise Error(error.kind, error.message) from None
        except Exception as error:  # the bridge testing helpers' FakeError, when installed
            if not hasattr(error, "kind"):
                raise
            raise Error(error.kind, str(error)) from None

    def call(self, verb: str, params: dict | None = None, **kwargs: Any) -> dict:
        params = params or {}
        self.calls.append((verb, params, kwargs))
        self._log(verb, params)
        key = f"{verb} {json.dumps(params, sort_keys=True, separators=(',', ':'))}"
        ttl = kwargs.get("ttl")
        try:
            answer = self._run(verb, params, bool(kwargs.get("write")))
        except Error as error:
            if kwargs.get("write"):
                self.invalidate(verb.partition(".")[0])
            if not ttl or key not in self._cache or error.kind in _NO_STALE:
                raise
            since, old = self._cache[key]
            return {**old, "stale": {"since": since, "error": error.kind}}
        if ttl:
            self._cache[key] = (str(answer.get("as_of", "")), answer)
        if kwargs.get("write"):
            for area in (verb.partition(".")[0], *kwargs.get("invalidate", ())):
                self.invalidate(area)
        return answer

    def describe(self, *, refresh: bool = False) -> dict:
        self._apply_mode("describe")
        wanted = os.environ.get(AREAS_ENV, ",".join(AREAS)).split(",")
        areas = [a for a in AREAS if a in wanted and a not in self._hidden]
        verbs = {
            f"{area}.{name}": entry
            for area in areas
            for name, entry in AREAS[area].VERBS.items()
            if f"{area}.{name}" not in self._hidden
        }
        return {"ok": True, "contract": "1.0", "verbs": verbs, "areas": dict.fromkeys(areas, "1.0")}

    def available(self, area: str | None = None) -> bool:
        try:
            areas = self.describe()["areas"]
        except Error:
            return False
        return area is None or area in areas

    def supports(self, verb: str) -> bool:
        return self.available() and verb in self.describe()["verbs"]

    def cached(self, prefix: str) -> list[tuple[str, dict]]:
        """The answers kept whose key starts with `prefix`, newest first, as the bridge's client
        gives them (another plugin's feed reads them)."""
        found = reversed(list(self._cache.items()))
        return [(key, answer) for key, (_, answer) in found if key.startswith(prefix)]

    def invalidate(self, area: str | None = None) -> None:
        for key in list(self._cache):
            if area is None or key.startswith(f"{area}."):
                del self._cache[key]

    def status(self) -> dict:
        ok = self.available()
        return {"configured": True, "ok": ok, "areas": {}, "error": "" if ok else "unavailable"}


class StandinBridge:
    """Contributor that provides the stand-in as `command-bridge.client`."""

    id = "command-bridge-standin"
    owner = "command-bridge"
    requires: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()

    def register(self, api: Any) -> None:
        api.services.provide("command-bridge.client", StandinClient(), version="1.0")


STANDIN = StandinBridge()
