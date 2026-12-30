"""Failed runs and runs that started agents, for `assistant-chat.feed_sources`."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping

from .board import Boards
from .model import epoch

log = logging.getLogger("orberad.schedules")

FEED_WINDOW_S = 86400


class RunsFeed:
    id = "schedules"
    label = "Schedules"

    def __init__(self, boards: Boards, settings: Callable[[], Mapping]) -> None:
        self._boards, self._settings = boards, settings

    def items(self, since: float, limit: int) -> list[dict]:
        """Newest first, at most `limit`, from the runs of the last day; never raises."""
        if not self._settings()["feed"]:
            return []
        try:
            start = max(since, self._boards.now() - FEED_WINDOW_S)
            answer = self._boards.runs(since=start, until=None, schedule=None, limit=500)
            found = [
                item
                for run in answer["runs"]
                if (epoch(run["end"] or run["start"]) or 0) >= since and (item := self._item(run))
            ]
        except Exception as error:  # the feed shows the other sources
            log.info("no feed items: %s", type(error).__name__)
            return []
        found.sort(key=lambda item: epoch(item["ts"]) or 0, reverse=True)
        return found[: max(0, limit)]

    def _item(self, run: dict) -> dict | None:
        agents = run["agents"]
        if run["status"] != "error" and not agents:
            return None
        name = self._boards.name_of(run["schedule"])
        item = {
            "id": f"schedules:{run['id']}",
            "ts": run["end"] or run["start"],
            "route": "x/schedules",
        }
        if run["status"] == "error":
            return {
                **item,
                "tone": "error",
                "title": f"{name} failed",
                "text": run["detail"],
                "ref": None,
            }
        n = len(agents)
        title = f"{name} started {n} agent{'' if n == 1 else 's'}"
        return {**item, "tone": "info", "title": title, "text": "", "ref": agents[0]}
