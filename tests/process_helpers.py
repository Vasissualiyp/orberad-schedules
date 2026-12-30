"""A person's command line and waiting, for the tests with processes."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from typing import Any

from agentctl_core.testing import web


def actl(env: Mapping[str, str], *args: str) -> subprocess.CompletedProcess:
    """`actl ...` as the person runs it, also when the tests themselves run inside an agent."""
    return subprocess.run(
        [sys.executable, "-P", "-c", web.PERSON, *args],
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def wait_for(check: Callable[[], Any], timeout: float = 40.0) -> Any:
    deadline = time.monotonic() + timeout
    while True:
        found = check()
        if found:
            return found
        assert time.monotonic() < deadline, "waited in vain"
        time.sleep(0.2)
