"""Made-up schedules and fakes for tests, screenshots and plugins that build on this one."""

from __future__ import annotations

from pathlib import Path

AREA_TARGETS = {
    "schedules": "orberad_schedules.testing.fake_schedules",
    "switch": "orberad_schedules.testing.fake_switch",
}


def fake_command_env(tmp: Path) -> dict[str, str]:
    """The ORBERAD_FAKE_BRIDGE_* values that make the bridge's fake program serve both areas."""
    state = Path(tmp) / "fake-bridge-state"
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    return {
        "ORBERAD_FAKE_BRIDGE_AREAS": ",".join(f"{a}={m}" for a, m in AREA_TARGETS.items()),
        "ORBERAD_FAKE_BRIDGE_STATE": str(state),
        "ORBERAD_FAKE_BRIDGE_LOG": str(Path(tmp) / "fake-bridge-calls.jsonl"),
    }
