"""A web server in a thread with the plugin, a stand-in bridge and the fixture backend."""

from __future__ import annotations

import json
from typing import Any

from agentctl_core.testing.web import InProcessServer
from agentctl_core.web.fixture import FixtureBackend

from actl_schedules import contributor
from actl_schedules.testing.standin import StandinBridge

BASE = "/api/x/schedules/"


class Api:
    """The server and its owner session; `get` and `post` check the status and give the JSON."""

    def __init__(self) -> None:
        self.backend = FixtureBackend(seed=0)
        self.server = InProcessServer([StandinBridge(), contributor], backend=self.backend)
        self.client: Any = self.server.booted.services.require("command-bridge.client")
        self.owner = self.server.session()

    def get(self, path: str, status: int = 200, session: Any = None) -> Any:
        reply = (session or self.owner).get(BASE + path)
        assert reply.status == status, (path, reply.status, reply.body)
        return reply.json()

    def post(self, name: str, body: dict, status: int = 200, session: Any = None) -> Any:
        reply = (session or self.owner).post(BASE + f"switches/{name}", body)
        assert reply.status == status, (name, reply.status, reply.body)
        return reply.json()

    def lines(self, folder: str) -> list[dict]:
        """The lines of the journal ("journal") or the audit log ("audit")."""
        paths = self.server.booted.paths
        if folder == "audit":
            files = [paths.state_dir / "auth" / "audit.jsonl"]
        else:
            files = sorted(paths.journal_dir.glob("*"))
        found = []
        for file in files:
            if file.is_file():
                found += [json.loads(line) for line in file.read_text().splitlines() if line]
        return found

    def stop(self) -> None:
        self.server.stop()
