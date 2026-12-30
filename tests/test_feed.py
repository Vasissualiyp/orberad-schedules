"""Failed runs and runs that started agents, for the assistant's feed."""

from __future__ import annotations

from orberad_schedules.feed import RunsFeed
from orberad_schedules.testing import data

DAY_AGO = data.NOW - 86400


def feed(world) -> RunsFeed:
    return RunsFeed(world.boards, lambda: world.settings)


def test_failures_and_runs_with_agents_of_the_last_day(world):
    agent = world.tag("price-watch:pw-9")
    items = feed(world).items(0, 50)
    assert [(i["id"], i["tone"], i["title"]) for i in items] == [
        ("schedules:pw-9", "info", "price-watch started 1 agent"),
        ("schedules:bp-31", "error", "backup-logs failed"),
    ]
    assert items[0]["ref"] == agent and items[0]["text"] == ""
    assert items[1]["text"] == "disk full on backup volume" and items[1]["ref"] is None
    assert all(i["route"] == "x/schedules" for i in items)
    assert items[1]["ts"] == "2030-06-01T02:27:00+00:00"
    assert feed(world).items(0, 1) == items[:1]
    assert feed(world).items(data.NOW - 3600, 50) == items[:1]


def test_nothing_when_turned_off_or_unreachable(world, standin):
    world.settings["feed"] = False
    assert feed(world).items(DAY_AGO, 50) == []
    world.settings["feed"] = True
    standin.mode("*", "fail:unavailable")
    assert feed(world).items(DAY_AGO, 50) == []
    standin.mode("*", "ok")
    standin.hide("schedules")
    assert feed(world).items(DAY_AGO, 50) == []
    assert feed(world).id == "schedules" and len(feed(world).label) <= 30
