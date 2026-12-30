"""The service: the board, the runs, the agents joined by their refs, the switches."""

from __future__ import annotations

import pytest

from orberad_schedules.board import agents_by_schedule, window_from
from orberad_schedules.model import SchedError
from orberad_schedules.testing import data


def test_agents_join_by_prefix_the_longest_id_first_and_by_exact_run(world):
    first = world.tag("pr-review:pr-17")
    second = world.tag("pr-review:pr-18")
    other = world.tag("pr-review-x:pr-17")
    board = world.boards.board()
    assert sorted(board["agents"]["pr-review"]) == sorted([first, second])
    assert set(board["agents"]) == {"pr-review"} and other
    runs = world.boards.runs(since=data.NOW - 7 * 86400, until=None, schedule=None)
    found = {r["id"]: r["agents"] for r in runs["runs"]}
    assert found["pr-17"] == [first] and found["bp-31"] == []


def test_ids_with_colons_do_not_swallow_each_other():
    class Card:
        sub = False
        state_since = "2030-01-01"

        def __init__(self, ref, value):
            self.ref, self.refs = ref, {"schedules": value}

    got = agents_by_schedule([Card("h/a", "a:b:r1"), Card("h/b", "a:r1")], ["a", "a:b"])
    assert got == {"a:b": ["h/a"], "a": ["h/b"]}


def test_next_runs_only_for_a_window_that_reaches_the_future(world):
    past = world.boards.runs(since=data.NOW - 86400, until=data.NOW - 3600, schedule=None)
    assert "next_runs" not in past
    assert world.client.calls[-1][1]["until"] == "2030-06-01T11:00:00Z"
    ahead = world.boards.runs(since=data.NOW - 86400, until=None, schedule="rss-fetch")
    assert ahead["next_runs"][0] == {"schedule": "rss-fetch", "at": "2030-06-01T12:10:00Z"}
    assert {n["schedule"] for n in ahead["next_runs"]} == {"rss-fetch"}
    asked = world.client.calls[-2]
    assert asked[0] == "schedules.runs" and "until" not in asked[1]


def test_a_window_a_day_old_is_cached_longer(world):
    world.boards.runs(since=data.NOW - 9 * 86400, until=data.NOW - 2 * 86400, schedule=None)
    assert world.client.calls[-1][2]["ttl"] == 3600


def test_the_board_answer(world):
    board = world.boards.board()
    assert board["can_switch"] is True and "stale" not in board
    assert [s["id"] for s in board["switches"]][:2] == ["pr-review", "deploy-staging"]
    assert board["as_of"] == data.AS_OF


def test_set_needs_the_typed_name_to_turn_a_guarded_switch_on_but_not_off(world):
    for typed in (None, "wrong"):
        with pytest.raises(SchedError, match="type the switch name"):
            world.boards.set("deploy-staging", True, typed=typed)
    assert not [c for c in world.client.calls if c[0] == "switch.set"] and not world.journal
    done = world.boards.set("deploy-staging", True, typed=" deploy-staging ")
    assert done["switch"]["on"] is True and done["text"] == "deploy-staging is on"
    assert world.boards.set("deploy-staging", False, typed=None)["switch"]["on"] is False
    assert world.journal == [
        ("schedules.changed", {"switch": "deploy-staging", "on": True}),
        ("schedules.changed", {"switch": "deploy-staging", "on": False}),
    ]


def test_set_refuses_an_unknown_switch_and_a_bad_name_before_any_write(world):
    for name, kind in (("nope", "not_found"), ("a b", "bad_request")):
        with pytest.raises(SchedError) as caught:
            world.boards.set(name, True, typed=None)
        assert caught.value.kind == kind
    assert not [c for c in world.client.calls if c[0] == "switch.set"]


def test_windows():
    assert window_from("2d", 1_000_000, "7d") == 1_000_000 - 2 * 86400
    assert window_from(None, 1_000_000, "1h") == 1_000_000 - 3600
    assert window_from("2030-06-01T12:00:00Z", 0, "7d") == data.NOW
    for bad in ("garbage", "9999999d", "-1d"):
        with pytest.raises(SchedError):
            window_from(bad, 0, "7d")


def test_the_board_names_the_zone_of_schedules_without_one(world):
    world.settings["timezone"] = "Europe/Paris"
    assert world.boards.board()["timezone"] == "Europe/Paris"


def test_a_switch_already_in_that_state_is_still_sent_and_the_surface_is_kept(world):
    world.boards.set("backup-logs", True, typed=None, surface="cli")  # it is on already
    world.boards.set("backup-logs", False, typed=None, surface="web")
    world.boards.set("backup-logs", False, typed=None, surface="<b>")
    sets = [c[1] for c in world.client.calls if c[0] == "switch.set"]
    assert sets == [{"id": "backup-logs", "on": v} for v in (True, False, False)]
    assert [event for _, event in world.journal] == [
        {"switch": "backup-logs", "on": True, "surface": "cli"},
        {"switch": "backup-logs", "on": False, "surface": "web"},
        {"switch": "backup-logs", "on": False},
    ]
