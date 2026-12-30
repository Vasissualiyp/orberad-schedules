"""Browser tests: a real server process (fixture backend, two agents that runs started) with the
plugin in `[plugins] paths` and the stand-in bridge, the made-up data standing around the
present."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from orberad.testing import browser, plugins, web

from orberad_schedules.testing.standin import AREAS_ENV, STATE_ENV

pytest.importorskip("playwright.sync_api")

sys.path.insert(0, str(Path(__file__).parent))  # for `ui`

import ui

ROOT = Path(__file__).resolve().parents[2]
CONTRIB = "orberad_schedules.testing.standin:STANDIN,orberad_schedules.testing.tagged:TAGGED"


def pytest_collection_modifyitems(items):
    here = Path(__file__).parent
    for item in items:
        if here in item.path.parents:
            item.add_marker(pytest.mark.e2e)


@pytest.fixture(scope="module", autouse=True)
def one_browser():
    with browser.shared_browsers():
        yield


class Server:
    def __init__(self, running: web.ServerProcess, state: Path) -> None:
        self.running, self.url, self.state = running, running.url, state
        self.http = web.pair(running.url, running.pair_link)

    def link(self, **extra) -> str:
        return self.http.post("/api/pair", {"via": "click", **extra}).json()["link"]

    def calls(self, verb: str) -> list[dict]:
        log = self.state / "calls.jsonl"
        lines = log.read_text("utf-8").splitlines() if log.exists() else []
        return [e["params"] for e in map(json.loads, lines) if e["verb"] == verb]

    def mode(self, verb: str, mode: str) -> None:
        """`ok`, `fail:<kind>` or `slow:<seconds>` of the stand-in; "*" means every verb."""
        path = self.state / "modes.json"
        modes = json.loads(path.read_text("utf-8")) if path.exists() else {}
        path.write_text(json.dumps({**modes, verb: mode}), "utf-8")


@pytest.fixture
def server(request, tmp_path, monkeypatch):
    """`@pytest.mark.parametrize("server", ["schedules"], indirect=True)` serves those areas."""
    monkeypatch.setenv("ORBERAD_HOME", str(tmp_path / "server"))
    home = plugins.home_with(ROOT, tmp_path / "server")
    state = tmp_path / "standin"
    state.mkdir()
    env = {
        "ORBERAD_HOME": str(home),
        "ORBERAD_CONTRIB": CONTRIB,
        "ORBERAD_HOST_NAME": "box1",
        "PYTHONPATH": str(ROOT / "src"),
        STATE_ENV: str(state),
        "ORBERAD_SCHEDULES_FAKE_NOW": "real",
        AREAS_ENV: getattr(request, "param", "schedules,switch"),
    }
    with web.ServerProcess("--fixture", "--seed", "0", env=env) as running:
        yield Server(running, state)


@pytest.fixture
def desktop(server):
    with ui.opened(server.link(), ui.DESKTOP) as page:
        yield page


@pytest.fixture
def phone(server):
    with ui.opened(server.link(), ui.PHONE) as page:
        yield page
