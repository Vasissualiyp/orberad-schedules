"""The plugin's settings. Neither names a program, file, host or address, so the web may change
them; both count from the next start."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from agentctl_core.kernel.contrib import SettingsSchema

log = logging.getLogger("actl.schedules")

SCHEMA: dict[str, Any] = {
    "type": "object",
    "title": "Schedules",
    "additionalProperties": False,
    "properties": {
        "timezone": {
            "type": "string",
            "default": "UTC",
            "maxLength": 64,
            "description": "IANA time zone for schedules that do not name one",
            "x-restart": True,
        },
        "feed": {
            "type": "boolean",
            "default": True,
            "description": "Show failed runs and runs that started agents in the assistant feed",
            "x-restart": True,
        },
    },
}


def contribution() -> SettingsSchema:
    return SettingsSchema(owner="schedules", scope="server", schema=SCHEMA)


def values(view: Mapping[str, Any]) -> dict[str, Any]:
    """Defaults applied; a zone the system does not know is "UTC" (logged)."""
    zone, feed = view.get("timezone"), view.get("feed")
    if zone is None:
        zone = "UTC"
    try:
        ZoneInfo(str(zone))
    except (ZoneInfoNotFoundError, ValueError, OSError):
        log.warning("the setting timezone names no known time zone, using UTC")
        zone = "UTC"
    return {"timezone": str(zone), "feed": feed if isinstance(feed, bool) else True}
