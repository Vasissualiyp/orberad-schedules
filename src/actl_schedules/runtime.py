"""The parts of the plugin, wired to what core offers. Building it writes and runs nothing."""

from __future__ import annotations

from typing import Any

from agentctl_core.kernel.types import Event

from .board import Boards
from .bridge import Bridge
from .feed import RunsFeed
from .settings import values


class Runtime:
    def __init__(self, api: Any) -> None:
        self._api = api
        self.booted: Any | None = None
        # read once: a changed setting counts from the next start
        self.settings = values(api.settings)
        self.boards = Boards(
            bridge=Bridge(lambda: self.service("command-bridge.client")),
            backend=lambda: self.service("core.backend"),
            settings=lambda: self.settings,
            clock=api.clock,
            journal=self.journal,
        )
        self.feed = RunsFeed(self.boards, lambda: self.settings)
        api.on_ready(self._ready)

    def _ready(self, booted: Any) -> None:
        self.booted = booted

    def service(self, name: str) -> Any | None:
        return None if self.booted is None else self.booted.services.get(name, ">=1,<2")

    def journal(self, name: str, data: dict) -> None:
        """An event of the plugin: a switch name, a boolean and where the change came from."""
        event = Event(name=name, scope=None, origin="plugin:schedules", data=data)
        try:
            self._api.journal().append(event)
        except (OSError, ValueError) as error:
            # The change itself is done; losing the live update is not a failure of it.
            self._api.log.warning("could not record %s: %s", name, type(error).__name__)
