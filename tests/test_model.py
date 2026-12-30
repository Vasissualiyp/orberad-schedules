"""Reading another program's answers: missing ids, unknown values, caps and control characters."""

from __future__ import annotations

import logging

from orberad_schedules import model
from orberad_schedules.testing import data


def test_plain():
    assert model.plain("  a\x07\x00b\x1b[31m  ", 100) == "a b [31m"
    assert model.plain("a\u202eb", 10) == "a b"
    assert model.plain("x" * 500, 300) == "x" * 300
    assert model.plain(None, 5) == "" and model.plain(12, 5) == ""


def test_rows_without_a_usable_id_are_dropped_and_counted(caplog):
    answer = [{"id": "ok"}, {"id": "no spaces"}, {"name": "x"}, {"id": 7}, "text"]
    with caplog.at_level(logging.WARNING, logger="orberad.schedules"):
        found = model.rows_from(answer, model.switch_from, "switch")
    assert [s.id for s in found] == ["ok"]
    assert "dropped 4" in caplog.text
    assert model.rows_from(None, model.switch_from, "switch") == ()


def test_defaults_and_unknown_status():
    switch = model.switch_from({"id": "s", "on": "yes", "guarded": 1})
    assert (switch.group, switch.on, switch.guarded) == ("Other", False, False)
    schedule = model.schedule_from(
        {"id": "s", "last": {"start": "2030-01-01T00:00:00Z", "status": "weird"}, "next": "soon"}
    )
    assert schedule.last.status == "skipped" and schedule.next is None and schedule.name == "s"
    assert model.schedule_from({"id": "s", "last": {"start": "never"}}).last is None
    run = model.run_from({"id": "r", "schedule": "s", "start": "2030-01-01T00:00:00Z"})
    assert run.status == "skipped" and run.agents_ref == "s:r"
    assert model.run_from({"id": "r", "schedule": "s", "start": "x"}) is None


def test_hostile_detail_is_capped_and_cleaned():
    hostile = next(r for r in data.runs_answer("2030-05-01T00:00:00Z")["runs"] if r["id"] == "x-1")
    detail = model.run_from(hostile).detail
    assert len(detail) == 300 and detail.startswith("<b>bold</b>") and "\x07" not in detail
