"""The Schedules plugin of agentctl-core."""

from __future__ import annotations

from pathlib import Path
from typing import Any

__version__ = "0.1.0"

_BASE = "/api/x/schedules/"


class _Contributor:
    id = "schedules"
    owner = "schedules"
    requires: tuple[str, ...] = ()
    optional = ("command-bridge", "assistant-chat")

    def register(self, api: Any) -> None:
        from .runtime import Runtime

        rt = Runtime(api)
        _cli(api)
        _web(api, rt)
        api.services.provide("schedules.board", rt.boards, version="1.0")
        # core ignores a contribution to a point of a plugin that is not there
        api.points.contribute("assistant-chat.feed_sources", rt.feed)


def _cli(api: Any) -> None:
    from agentctl_core.kernel.contrib import CliCommand

    api.points.contribute(
        "core.cli",
        CliCommand(
            name="schedules",
            help="your assistant's scheduled jobs and their switches",
            target="actl_schedules.cli:COMMAND",
            # a switch is changed by a person only, and agents see nothing of the schedules
            inside_agent="refuse",
        ),
    )


def _web(api: Any, rt: Any) -> None:
    from agentctl_core.kernel.contrib import AssetBundle, Policy, RateCategory, Route, SseEvent

    from .routes import Handlers
    from .settings import contribution

    handlers = Handlers(lambda: rt.boards)
    api.points.contribute("core.settings", contribution())
    api.points.contribute("core.rate_limits", RateCategory("schedules-switch", 6))
    for name in ("status", "board", "runs"):
        route = Route("GET", _BASE + name, getattr(handlers, name), Policy(role="owner"))
        api.points.contribute("core.routes", route)
    policy = Policy(
        role="owner",
        human=True,
        rate="schedules-switch",
        audit="schedules.switch",
        # the audit line keeps the switch name and booleans, never a typed text
        audit_text=False,
        max_body=4096,
    )
    api.points.contribute(
        "core.routes",
        # {id}: core names it as the target of the audit line
        Route("POST", _BASE + "switches/{id}", handlers.switch, policy),
    )
    api.points.contribute(
        "core.sse_events",
        SseEvent(
            name="schedules.changed",
            scope="all",
            role="owner",
            project=lambda e: {"switch": e.data.get("switch"), "on": e.data.get("on")},
        ),
    )
    static = Path(__file__).parent / "static"
    bundle = AssetBundle("schedules", str(static), entries=("entry.js",), css=("schedules.css",))
    api.points.contribute("core.assets", bundle)


contributor = _Contributor()
