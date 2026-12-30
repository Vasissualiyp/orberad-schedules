"""Future runs from the trigger expression."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from orberad_schedules import ticks
from orberad_schedules.model import Schedule


def ts(text: str) -> float:
    return datetime.fromisoformat(text).timestamp()


def hm(times: list[float], form: str = "%H:%M") -> list[str]:
    return [datetime.fromtimestamp(t, UTC).strftime(form) for t in times]


def run(schedule, start, end, now=None, zone="UTC"):
    start, end = ts(start), ts(end)
    return ticks.ticks(schedule, start, end, now=start if now is None else now, default_tz=zone)


def test_parse_expr():
    assert ticks.parse_expr("every 2h") == ("every", 7200)
    assert ticks.parse_expr("every 30 min") == ("every", 1800)
    assert ticks.parse_expr("every 1 day") == ("every", 86400)
    assert ticks.parse_expr("every 45 sec") == ("every", 45)
    assert ticks.parse_expr("0 3 * * *")[0] == "cron"
    assert ticks.parse_expr("*/15 * * * *")[1][0] == {0, 15, 30, 45}
    assert ticks.parse_expr("0 3 * * 7")[1][4] == {0}
    assert ticks.parse_expr("5-10/2 1,3 * * *")[1][:2] == ({5, 7, 9}, {1, 3})
    bad = ("", "whenever", "61 * * * *", "* * * *", "every 0h", "*/0 * * * *", "5-1 * * * *", None)
    for text in bad:
        assert ticks.parse_expr(text) is None, text


def cron(expr: str, tz: str = "Europe/Paris", **more) -> Schedule:
    return Schedule("s", "s", expr=expr, tz=tz, **more)


def test_cron_ticks_in_the_zone_of_the_schedule_across_both_clock_changes():
    daily = cron("0 3 * * *")
    got = run(daily, "2030-03-29T00:00:00+00:00", "2030-04-02T00:00:00+00:00")
    assert hm(got, "%d %H:%M") == ["29 02:00", "30 02:00", "31 01:00", "01 01:00"]
    got = run(daily, "2030-10-26T00:00:00+00:00", "2030-10-29T00:00:00+00:00")
    assert hm(got, "%d %H:%M") == ["26 01:00", "27 02:00", "28 02:00"]


def test_a_local_time_the_clocks_jump_over_is_skipped():
    got = run(cron("30 2 * * *"), "2030-03-30T00:00:00+00:00", "2030-04-02T00:00:00+00:00")
    assert hm(got, "%d %H:%M") == ["30 01:30", "01 00:30"]


def test_day_of_month_and_day_of_week_both_set_match_either():
    got = run(cron("0 0 10 * 1", "UTC"), "2030-06-01T00:00:00+00:00", "2030-06-18T00:00:00+00:00")
    assert hm(got, "%d") == ["03", "10", "17"]


def test_inactive_and_unreadable():
    everything = ("2030-06-01T00:00:00+00:00", "2030-06-08T00:00:00+00:00")
    assert run(cron("0 3 * * *", active=False), *everything) == []
    nxt = "2030-06-02T16:00:00Z"
    assert run(Schedule("s", "s", expr="bogus", next=nxt), *everything) == [ts(nxt)]
    assert run(Schedule("s", "s", expr="bogus", next="2030-07-02T16:00:00Z"), *everything) == []
    assert run(Schedule("s", "s", expr="every 1h"), *everything) == []  # no anchor


def test_interval_ticks_anchor_on_next_never_before_now_and_are_capped():
    every = Schedule("s", "s", expr="every 2h", next="2030-06-01T10:00:00Z")
    got = run(
        every,
        "2030-06-01T00:00:00+00:00",
        "2030-06-01T21:00:00+00:00",
        now=ts("2030-06-01T15:00:00+00:00"),
    )
    assert hm(got) == ["16:00", "18:00", "20:00"]
    minutely = Schedule("s", "s", expr="every 1m", next="2030-06-01T10:00:00Z")
    far = run(minutely, "2030-06-01T00:00:00+00:00", "2035-06-01T00:00:00+00:00")
    assert len(far) == ticks.TICKS_MAX


def test_an_unknown_zone_uses_the_setting_and_logs_the_id_only(caplog):
    ticks._UNKNOWN_ZONES.clear()
    lost = Schedule("lost", "Secret name", expr="0 3 * * *", tz="Mars/Olympus")
    with caplog.at_level(logging.WARNING, logger="orberad.schedules"):
        for _ in range(2):
            got = run(
                lost,
                "2030-06-01T00:00:00+00:00",
                "2030-06-02T00:00:00+00:00",
                zone="Europe/Paris",
            )
    assert hm(got) == ["01:00"]
    assert len(caplog.records) == 1
    assert "lost" in caplog.text and "Secret" not in caplog.text and "Mars" not in caplog.text


def test_a_cron_that_never_matches_ends():
    assert run(cron("0 0 30 2 *"), "2030-01-01T00:00:00+00:00", "9000-01-01T00:00:00+00:00") == []


def test_next_runs_merges_sorts_and_caps():
    a = Schedule("a", "a", expr="every 2h", next="2030-06-01T16:00:00Z")
    b = Schedule("b", "b", expr="every 1h", next="2030-06-01T16:00:00Z")
    start, end = ts("2030-06-01T15:00:00+00:00"), ts("2030-06-01T19:00:00+00:00")
    rows = ticks.next_runs([b, a], start, end, now=start, default_tz="UTC", limit=3)
    assert rows == [
        {"schedule": "a", "at": "2030-06-01T16:00:00Z"},
        {"schedule": "b", "at": "2030-06-01T16:00:00Z"},
        {"schedule": "b", "at": "2030-06-01T17:00:00Z"},
    ]


def test_a_local_time_that_happens_twice_runs_once():
    """On 2030-10-27 Paris turns back from 03:00 to 02:00: 02:30 is there twice, cron runs once."""
    got = run(cron("30 2 * * *"), "2030-10-26T00:00:00+00:00", "2030-10-29T00:00:00+00:00")
    assert hm(got, "%d %H:%M") == ["26 00:30", "27 00:30", "28 01:30"]


def test_an_hourly_cron_on_the_short_and_the_long_day():
    spring = run(cron("0 * * * *"), "2030-03-30T23:00:00+00:00", "2030-03-31T22:00:00+00:00")
    autumn = run(cron("0 * * * *"), "2030-10-26T22:00:00+00:00", "2030-10-27T23:00:00+00:00")
    assert len(spring) == 23 and len(autumn) == 24  # 02:00 is skipped; 02:00 again is not doubled
    assert len(set(autumn)) == len(autumn)


def test_one_day_field_alone_restricts_by_itself_and_both_match_either():
    window = ("2030-06-01T00:00:00+00:00", "2030-06-18T00:00:00+00:00")
    assert hm(run(cron("0 0 10 * *", "UTC"), *window), "%d") == ["10"]
    assert hm(run(cron("0 0 * * 1", "UTC"), *window), "%d") == ["03", "10", "17"]
    assert hm(run(cron("0 0 */7 * 2", "UTC"), *window), "%d") == ["01", "04", "08", "11", "15"]
