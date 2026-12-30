"""Shared by all tests: core's isolation, where the bridge is, a stand-in bridge and a board over
it. A fresh clone needs core (with its dev extra) and no PYTHONPATH."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _checkout(env: str = "ORBERAD_BRIDGE", name: str = "orberad-command-bridge") -> Path | None:
    """The checkout the environment names, else the one beside this clone."""
    named = os.environ.get(env) or ROOT.parent / name
    path = Path(named).expanduser().resolve()
    return path if (path / "src").is_dir() else None


BRIDGE = _checkout()
CHAT = _checkout("ORBERAD_ASSISTANT_CHAT", "orberad-assistant-chat")
NO_BRIDGE = (
    "This test needs the command-bridge plugin: clone orberad-command-bridge beside this clone, "
    "or set ORBERAD_BRIDGE."
)
NO_CHAT = (
    "This test needs the assistant-chat plugin: clone orberad-assistant-chat beside this clone, "
    "or set ORBERAD_ASSISTANT_CHAT."
)
sys.path[:0] = [str(t / "src") for t in (ROOT, BRIDGE, CHAT) if t]

pytest_plugins = ["orberad.testing.isolation"]

from orberad.kernel.clock import FakeClock  # noqa: E402 - the path is set above
from orberad.model.types import Actor, StartSpec  # noqa: E402
from orberad.web.fixture import FixtureBackend  # noqa: E402

from orberad_schedules.board import Boards  # noqa: E402
from orberad_schedules.bridge import Bridge  # noqa: E402
from orberad_schedules.testing import data  # noqa: E402
from orberad_schedules.testing.standin import StandinClient  # noqa: E402

if BRIDGE:
    from orberad_command_bridge.testing.pytest_plugin import fake_bridge  # noqa: F401


@pytest.fixture
def bridge_tree() -> Path:
    if BRIDGE is None:
        pytest.skip(NO_BRIDGE)
    return BRIDGE


@pytest.fixture
def chat_tree() -> Path:
    if CHAT is None:
        pytest.skip(NO_CHAT)
    return CHAT


@pytest.fixture(autouse=True)
def own_records(monkeypatch):
    """Core keeps the records context of the first ORBERAD_HOME it saw; each test has its own."""
    from orberad.agents import records

    monkeypatch.setattr(records, "_current", None)


@pytest.fixture
def standin(tmp_path) -> StandinClient:
    return StandinClient(tmp_path / "standin")


@dataclass
class World:
    boards: Boards
    client: object
    backend: FixtureBackend
    clock: FakeClock
    journal: list = field(default_factory=list)
    settings: dict = field(default_factory=dict)

    def tag(self, value: str, *, name: str = "") -> str:
        """An agent of the fixture that a run started; returns its ref."""
        spec = StartSpec(
            kind="fake",
            cwd="/home/alice/src/demo-project",
            actor=Actor("cli", human=True),
            name=name or None,
            refs={"schedules": value},
        )
        return self.backend.start(spec).ref


def make_world(client) -> World:
    clock = FakeClock(start=data.NOW)
    backend = FixtureBackend(seed=0)
    settings = {"timezone": "UTC", "feed": True}
    journal: list = []
    boards = Boards(
        bridge=Bridge(lambda: client),
        backend=lambda: backend,
        settings=lambda: settings,
        clock=clock,
        journal=lambda name, event: journal.append((name, event)),
    )
    return World(boards, client, backend, clock, journal, settings)


@pytest.fixture
def world(standin) -> World:
    return make_world(standin)
