"""`orberad schedules` in a process of its own, over the stand-in."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from orberad.testing import plugins

from orberad_schedules.cli import text_ls, text_runs
from orberad_schedules.testing import data
from process_helpers import orberad

ROOT = Path(__file__).resolve().parents[1]

STANDIN = "orberad_schedules.testing.standin:STANDIN"


@pytest.fixture
def env(tmp_path, monkeypatch):
    home = plugins.home_with(ROOT, tmp_path / "cli")
    return {
        "ORBERAD_HOME": str(home),
        "ORBERAD_CONTRIB": STANDIN,
        "ORBERAD_SCHEDULES_STANDIN_STATE": str(tmp_path / "standin"),
        "PYTHONPATH": str(ROOT / "src"),
    }


def test_ls_text_and_json(env):
    done = orberad(env, "schedules", "ls", "--json")
    assert done.returncode == 0, done.stderr
    assert len(json.loads(done.stdout)["switches"]) == 5
    text = orberad(env, "schedules").stdout
    assert "Code:" in text and "○ deploy-staging" in text and "guarded" in text
    assert "● backup-logs" in text and "04:15 daily" in text
    assert "last failed" in text and "last error" not in text  # the words of the page
    assert "◇ timer-sync" in text and "next 2030-06-01T13:00:00+00:00" in text


def test_runs_of_a_name_that_cannot_be_one(env):
    done = orberad(env, "schedules", "runs", "--name", "a b", "--json")
    assert done.returncode == 2 and json.loads(done.stderr)["code"] == "bad_request"


def test_runs(env):
    done = orberad(
        env, "schedules", "runs", "--since", "2030-06-01T00:00:00Z", "--name", "rss-fetch"
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.count("rss-fetch") == 8


def test_on_and_off_need_yes_and_a_guarded_one_the_name(env):
    done = orberad(env, "schedules", "off", "backup-logs")
    assert done.returncode == 2 and "add --yes" in done.stderr
    done = orberad(env, "schedules", "off", "backup-logs", "--yes")
    assert done.returncode == 0 and done.stdout.strip() == "backup-logs is off"
    done = orberad(env, "schedules", "on", "deploy-staging", "--yes")
    assert done.returncode == 2 and "--typed deploy-staging" in done.stderr, done.stderr
    done = orberad(env, "schedules", "on", "deploy-staging", "--typed", "deploy", "--yes")
    assert done.returncode == 2 and "--typed deploy-staging" in done.stderr, done.stderr
    done = orberad(env, "schedules", "on", "deploy-staging", "--typed", "deploy-staging", "--yes")
    assert done.returncode == 0, done.stderr
    done = orberad(env, "schedules", "off", "nope", "--yes", "--json")
    assert done.returncode == 4 and json.loads(done.stderr)["code"] == "not_found"


def test_inside_an_agent_nothing_is_shown_or_changed(env):
    inside = {**env, "ORBERAD_AGENT": "fake-0a1b2c3d4e5f"}
    for args in (["ls", "--json"], ["off", "backup-logs", "--yes"]):
        done = orberad(inside, "schedules", *args)
        assert done.returncode == 3 and "backup" not in done.stdout, done.stdout
    assert not (Path(env["ORBERAD_SCHEDULES_STANDIN_STATE"]) / "switches.json").exists()


def test_the_text_says_when_it_is_out_of_date():
    board = {
        "switches": [],
        "schedules": [],
        "notes": ["the run history is being rebuilt"],
        "stale": {"since": data.AS_OF},
    }
    assert "note: the run history is being rebuilt" in text_ls(board, data.NOW)
    assert text_ls(board, data.NOW).endswith("(out of date)")
    assert text_runs({"runs": []}, {}) == "no runs"


def test_runs_name_the_schedule_and_the_agents():
    run = {"schedule": "s1", "start": data.AS_OF, "status": "ok", "detail": "", "agents": ["h/a"]}
    text = text_runs({"runs": [run]}, {"s1": "Morning review", "h/a": "reviewer"})
    assert "Morning review" in text and "→ reviewer" in text and "h/a" not in text


def test_a_change_from_the_command_line_leaves_a_trace(env):
    """Core keeps no audit log for commands; the journal event says where a change came from."""
    done = orberad(env, "schedules", "off", "backup-logs", "--yes")
    assert done.returncode == 0, done.stderr
    events = [
        json.loads(line)
        for file in (Path(env["ORBERAD_HOME"]) / "state").rglob("*")
        if file.is_file() and file.suffix in ("", ".jsonl")
        for line in file.read_text(errors="replace").splitlines()
        if "schedules.changed" in line
    ]
    assert [e["data"] for e in events] == [{"switch": "backup-logs", "on": False, "surface": "cli"}]
