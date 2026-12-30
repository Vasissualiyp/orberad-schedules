"""The plugin on a real server: real backend, real command-bridge with its fake program, real tmux
and the fake agent. Core's refs, its journal and its event stream are real."""

from __future__ import annotations

from pathlib import Path

import pytest
from orberad.agents import records
from orberad.testing import plugins, web

from process_helpers import orberad, wait_for

ROOT = Path(__file__).resolve().parents[1]

BASE = "/api/x/schedules/"


@pytest.fixture
def server(bridge_tree, real_tmux_bin, request, tmp_path, monkeypatch):
    fake = request.getfixturevalue("fake_bridge")  # there only with the bridge
    fake.area("schedules", "orberad_schedules.testing.fake_schedules")
    fake.area("switch", "orberad_schedules.testing.fake_switch")
    home = plugins.home_with([ROOT, bridge_tree], tmp_path / "orberad-server")
    fake.write_config(home)
    env = {"ORBERAD_HOME": str(home)}
    monkeypatch.setenv("ORBERAD_HOME", str(home))
    with web.ServerProcess(env=env) as running:
        running.http = web.pair(running.url, running.pair_link)
        running.env, running.home, running.fake = env, home, fake
        try:
            yield running
        finally:
            records.context().tmux().kill_server()


def _refs(server) -> set[str]:
    return {card["ref"] for card in server.http.get("/api/fleet").json()["cards"]}


def test_schedules_on_a_real_server(server, tmp_path):
    http = server.http

    def get(path: str, status: int = 200) -> dict:
        reply = http.get(BASE + path)
        assert reply.status == status, (path, reply.status, reply.body, server.stderr)
        return reply.json()

    def switch(name: str, on: bool, status: int = 200, **more) -> dict:
        body = {"on": on, "confirm": True, "via": "click", **more}
        reply = http.post(f"{BASE}switches/{name}", body)
        assert reply.status == status, (name, reply.status, reply.body, server.stderr)
        return reply.json()

    def on(name: str) -> bool:
        return next(s["on"] for s in get("board")["switches"] if s["id"] == name)

    board = get("board")
    assert len(board["switches"]) == 5 and len(board["schedules"]) == 7 and board["agents"] == {}

    # an agent that a run started, tagged the way the contract document says
    work: Path = tmp_path / "work"
    work.mkdir()
    before = _refs(server)
    done = orberad(
        server.env,
        "new",
        "-k",
        "fake",
        "-C",
        str(work),
        "--origin",
        "my-assistant",
        "--ref",
        "schedules=pr-review:pr-17",
        "hello",
    )
    assert done.returncode == 0, done.stderr
    ref = wait_for(lambda: next(iter(_refs(server) - before), None))
    wait_for(lambda: get("board")["agents"].get("pr-review") == [ref])
    runs = get("runs?schedule=pr-review&since=2030-01-01T00:00:00Z")
    assert runs["runs"][0]["agents"] == [ref]

    # switch off and on; a guarded one needs its name
    assert switch("backup-logs", False)["text"] == "backup-logs is off"
    assert on("backup-logs") is False
    switch("deploy-staging", True, 400)
    assert on("deploy-staging") is False
    switch("deploy-staging", True, typed="deploy-staging")
    assert on("deploy-staging") is True
    sets = [c for c in server.fake.calls() if c["verb"] == "switch.set"]
    assert [c["request"]["params"]["id"] for c in sets] == ["backup-logs", "deploy-staging"]

    # the command line in another process: the server's cache notices the write
    done = orberad(server.env, "schedules", "on", "backup-logs", "--yes")
    assert done.returncode == 0, done.stderr
    assert on("backup-logs") is True
    inside = orberad({**server.env, "ORBERAD_AGENT": ref.split("/")[1]}, "schedules", "ls")
    assert inside.returncode == 3 and "backup-logs" not in inside.stdout

    # the change reaches the journal with a switch name and a boolean, no summary
    state = server.home / "state"
    kept = [
        f
        for f in state.rglob("*")
        if f.is_file() and ("journal" in f.parts[-2] or "audit" in f.name)
    ]
    written = server.stderr + "".join(f.read_text(errors="replace") for f in kept)
    assert "schedules.changed" in written and "schedules.switch" in written
    for private in ("Copy new logs", "disk full"):
        assert private not in written, private
