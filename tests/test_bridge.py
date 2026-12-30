"""The one module that knows the bridge: every verb, the errors, stale answers."""

from __future__ import annotations

import pytest

from orberad_schedules.bridge import Bridge, map_error
from orberad_schedules.model import SchedError
from orberad_schedules.testing.standin import Error


def test_each_verb(standin):
    bridge = Bridge(lambda: standin)
    assert bridge.state() == "ok" and bridge.can_switch()
    board = bridge.board()
    assert len(board.switches) == 5 and len(board.schedules) == 7 and board.stale is None
    runs = bridge.runs("2030-05-01T00:00:00Z", None, "rss-fetch", 3)
    assert [r.id for r in runs.runs] == ["rf-8", "rf-7", "rf-6"] and runs.truncated
    done = bridge.set("backup-logs", False)
    assert done["text"] == "backup-logs is off" and done["switch"].on is False
    assert {s.id: s.on for s in bridge.board().switches}["backup-logs"] is False
    verbs = [verb for verb, _, _ in standin.calls]
    assert verbs == ["schedules.list", "schedules.runs", "switch.set", "schedules.list"]
    assert all(kwargs["context_source"] == "schedules" for _, _, kwargs in standin.calls)
    assert standin.calls[2][2]["write"] is True
    assert standin.calls[2][2]["invalidate"] == ("schedules",)


def test_the_error_table():
    table = {
        ("not_found", "switch.set"): ("not_found", "no such switch"),
        ("not_configured", "schedules.list"): ("not_configured", "does not report schedules"),
        ("unsupported", "schedules.list"): ("not_configured", "does not report schedules"),
        ("unsupported", "switch.set"): ("unsupported", "does not offer switching"),
        ("unavailable", "schedules.list"): ("unavailable", "cannot be reached"),
        ("upstream", "schedules.list"): ("unavailable", "cannot be reached"),
        ("lock", "switch.set"): ("unavailable", "cannot be reached"),
        ("forbidden", "switch.set"): ("refused", "refused this"),
        ("usage", "switch.set"): ("bad_request", "refused the request"),
    }
    for (kind, verb), (mapped, words) in table.items():
        found = map_error(Error(kind, "secret detail"), verb)
        assert found.kind == mapped and words in found.message and "secret" not in found.message


def test_stale_answers_pass_through_and_unreachable_is_not_absent(standin):
    bridge = Bridge(lambda: standin)
    bridge.board()
    standin.mode("*", "fail:unavailable")
    assert bridge.board().stale["error"] == "unavailable"
    assert bridge.state() == "unreachable" and not bridge.can_switch()
    with pytest.raises(SchedError) as caught:
        bridge.runs("2030-05-01T00:00:00Z", None, None, 10)
    assert caught.value.kind == "unavailable"


def test_absent(standin):
    assert Bridge(lambda: None).state() == "absent"
    with pytest.raises(SchedError, match="does not report"):
        Bridge(lambda: None).board()
    standin.hide("switch.set")
    assert not Bridge(lambda: standin).can_switch()
    with pytest.raises(SchedError) as caught:
        Bridge(lambda: standin).set("backup-logs", False)
    assert caught.value.kind == "unsupported"
    standin.hide("schedules")
    assert Bridge(lambda: standin).state() == "absent"
