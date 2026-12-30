"""The routes over a real web server: who may, what a switch needs, what is written down."""

from __future__ import annotations

import json

import pytest

OFF = {"on": False, "confirm": True, "via": "click"}
ON = {"on": True, "confirm": True, "via": "click"}


@pytest.fixture
def api():
    from web_server import Api

    found = Api()
    yield found
    found.stop()


def test_a_viewer_gets_nothing(api):
    viewer = api.server.session(role="viewer")
    for path in ("status", "board", "runs"):
        api.get(path, 403, viewer)
    api.post("backup-logs", OFF, 403, viewer)
    assert not api.client.calls


def test_reading(api):
    assert api.get("status") == {"source": "bridge", "can_switch": True}
    board = api.get("board")
    assert len(board["switches"]) == 5 and board["can_switch"] is True
    runs = api.get("runs?schedule=backup-logs&since=2030-01-01T00:00:00Z&limit=1")
    assert [r["id"] for r in runs["runs"]] == ["bp-31"] and runs["truncated"]
    for bad in ("runs?limit=0", "runs?limit=501", "runs?since=x", "runs?schedule=a%20b"):
        assert api.get(bad, 400)["code"] == "bad_request"


def test_fresh_asks_again(api):
    api.get("board")
    api.get("board?fresh=1")
    assert [kwargs["ttl"] for verb, _, kwargs in api.client.calls if verb == "schedules.list"] == [
        60,
        1,
    ]


def test_no_source_and_unreachable(api):
    api.client.hide("schedules")
    why = {"source": None, "why": "your assistant does not report schedules"}
    assert api.get("board") == why and api.get("runs") == why
    assert api.get("status")["source"] is None
    assert api.post("backup-logs", OFF, 409)["code"] == "not_configured"
    api.client._hidden.clear()
    api.client.mode("*", "fail:unavailable")
    assert api.get("board", 503)["code"] == "unavailable"
    assert api.get("status")["why"] == "your assistant cannot be reached right now"


def test_switching(api):
    assert api.post("backup-logs", {**OFF, "confirm": False}, 400)["code"] == "bad_request"
    api.post("backup-logs", {"on": False, "via": "click"}, 400)
    api.post("backup-logs", {**OFF, "on": "no"}, 400)
    api.post("backup-logs", {**OFF, "typed": 7}, 400)
    done = api.post("backup-logs", OFF)
    assert done["text"] == "backup-logs is off" and done["switch"]["on"] is False


def test_a_person_is_needed(api):
    reply = api.owner.post("/api/x/schedules/switches/backup-logs", {"on": False, "confirm": True})
    assert reply.status == 403, reply.body
    assert not [c for c in api.client.calls if c[0] == "switch.set"]


def test_guarded(api):
    assert api.post("deploy-staging", ON, 400)["error"] == "type the switch name to turn it on"
    api.post("deploy-staging", {**ON, "typed": "deploy"}, 400)
    assert api.post("deploy-staging", {**ON, "typed": "deploy-staging"})["switch"]["on"] is True


def test_missing_switching_and_unknown_switch(api):
    assert api.post("nope", OFF, 404)["code"] == "not_found"
    api.client.hide("switch.set")
    assert api.post("backup-logs", OFF, 409)["code"] == "unsupported"
    assert api.get("board")["can_switch"] is False


def test_audit_journal_and_rate(api):
    api.post("backup-logs", {**OFF, "typed": "my secret words"})
    [line] = [e for e in api.lines("audit") if e.get("action") == "schedules.switch"]
    written = json.dumps(line)
    assert "disk" not in written and "Copy new logs" not in written
    assert "secret" not in written and line["args"]["on"] is False
    assert line["target"] == "backup-logs"  # which switch, from the path
    [event] = [e for e in api.lines("journal") if "schedules.changed" in json.dumps(e)]
    assert event["data"] == {"switch": "backup-logs", "on": False, "surface": "web"}
    statuses = [
        api.owner.post("/api/x/schedules/switches/backup-logs", OFF).status for _ in range(7)
    ]
    assert statuses[:5] == [200] * 5 and statuses[-1] == 429


def test_the_error_table_of_the_switch(api):
    """Each answer of the assistant as the page gets it: kind and status."""
    table = {
        "forbidden": (409, "refused"),
        "usage": (400, "bad_request"),
        "upstream": (503, "unavailable"),
        "lock": (503, "unavailable"),
        "unavailable": (503, "unavailable"),
        "unsupported": (409, "unsupported"),
    }
    for kind, (status, code) in table.items():
        api.client.mode("switch.set", f"fail:{kind}")
        assert api.post("backup-logs", OFF, status)["code"] == code, kind


def test_a_viewer_is_refused_before_any_check_of_the_body(api):
    viewer = api.server.session(role="viewer")
    for body in ({}, ON, {**ON, "typed": "deploy-staging"}):
        api.post("deploy-staging", body, 403, viewer)
    for path in ("status", "board?fresh=1", "runs?schedule=backup-logs", "runs?limit=0"):
        api.get(path, 403, viewer)
    assert not api.client.calls
