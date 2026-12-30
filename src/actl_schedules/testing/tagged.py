"""For browser tests and screenshots on the fixture server only: two made-up agents that a run
started. ACTL_CONTRIB entry: `actl_schedules.testing.tagged:TAGGED`."""

from __future__ import annotations

from typing import Any

from agentctl_core.model.types import Actor, StartSpec

AGENTS = (("pr-review:pr-17", "yesterday-review"), ("price-watch:pw-9", "price-watch"))


class TaggedAgents:
    id = "schedules-tagged-agents"
    owner = "schedules-tagged-agents"
    requires: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()

    def register(self, api: Any) -> None:
        api.on_ready(self._start)

    def _start(self, booted: Any) -> None:
        backend = booted.services.require("core.backend")
        if not hasattr(backend, "step"):  # the fixture backend only: it starts no process
            return
        for value, name in AGENTS:
            spec = StartSpec(
                kind="fake",
                cwd="/home/alice/src/demo-project",
                actor=Actor("cli", human=True),
                name=name,
                refs={"schedules": value},
            )
            backend.start(spec)


TAGGED = TaggedAgents()
