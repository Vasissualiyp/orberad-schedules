"""The fake areas keep the switches they were told about."""

from __future__ import annotations

import pytest

from orberad_schedules.testing import data, fake_command_env, fake_schedules, fake_switch
from orberad_schedules.testing.standin import FakeError


def test_state_progression(tmp_path):
    before = fake_schedules.handle("list", {}, state=tmp_path)
    assert {s["id"]: s["on"] for s in before["switches"]}["deploy-staging"] is False
    done = fake_switch.handle(
        "set", {"params": {"id": "deploy-staging", "on": True}}, state=tmp_path
    )
    assert done["text"] == "deploy-staging is on" and done["switch"]["on"] is True
    after = fake_schedules.handle("list", {}, state=tmp_path)
    [deploy] = [s for s in after["schedules"] if s["id"] == "deploy-staging"]
    assert deploy["active"] is True and deploy["next"]
    with pytest.raises((FakeError, Exception), match="no such switch"):
        fake_switch.handle("set", {"params": {"id": "nope", "on": True}}, state=tmp_path)


def test_runs_filter_by_window_and_schedule():
    got = data.runs_answer("2030-06-01T00:00:00Z", "2030-06-01T03:00:00Z")
    assert [r["id"] for r in got["runs"]] == ["cc-4", "bp-31"]
    assert data.runs_answer("2030-05-01T00:00:00Z", schedule="pr-review")["runs"][0]["id"] == (
        "pr-17"
    )


def test_the_data_can_stand_around_the_present():
    shift = 1000 * 86400
    moved = data.board_answer(shift=shift)
    assert moved["as_of"] > data.AS_OF
    [logs] = [s for s in moved["schedules"] if s["id"] == "backup-logs"]
    assert logs["next"] and logs["next"] > moved["as_of"]


def test_the_environment_of_the_fake_program(tmp_path):
    env = fake_command_env(tmp_path)
    assert "schedules=orberad_schedules.testing.fake_schedules" in env["ORBERAD_FAKE_BRIDGE_AREAS"]
    assert "switch=orberad_schedules.testing.fake_switch" in env["ORBERAD_FAKE_BRIDGE_AREAS"]


def test_the_standin_gives_its_kept_answers_like_the_client(standin):
    assert standin.cached("schedules.") == []
    board = standin.call("schedules.list", {}, ttl=30)
    standin.call("schedules.list", {"x": 1})  # no ttl: not kept
    assert standin.cached("schedules.") == [("schedules.list {}", board)]
    assert standin.cached("conv.list ") == []
    standin.invalidate("schedules")
    assert standin.cached("schedules.") == []
