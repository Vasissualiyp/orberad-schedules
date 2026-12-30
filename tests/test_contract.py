"""What core's plugin check says, what the plugin registers, and its settings."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from orberad.testing import plugins, web

from orberad_schedules.settings import SCHEMA, values

ROOT = Path(__file__).resolve().parents[1]

STANDIN = "orberad_schedules.testing.standin:STANDIN"


def test_the_manifest_and_the_tree():
    assert plugins.contract(ROOT) == []


def boot(tmp_path, monkeypatch, *, trees=(ROOT,), standin=True, config=""):
    home = plugins.home_with(list(trees), tmp_path / "boot")
    if config:
        (home / "config" / "config.toml").write_text(config)
    if standin:
        monkeypatch.setenv("ORBERAD_CONTRIB", STANDIN)
    return plugins.boot_with(list(trees), home=home)


def test_what_is_registered(tmp_path, monkeypatch):
    booted = boot(tmp_path, monkeypatch)
    assert {e.id: e.status for e in booted.report}["schedules"] == "ok", booted.report
    assert booted.services.version("schedules.board") == "1.0"
    points = booted.points
    routes = [r for r in points.items("core.routes") if r.path.startswith("/api/x/schedules/")]
    assert len(routes) == 4 and all(r.policy.role == "owner" for r in routes)
    [post] = [r for r in routes if r.method == "POST"]
    assert post.policy.human and post.policy.rate == "schedules-switch"
    assert post.policy.audit == "schedules.switch"
    [command] = [c for c in points.items("core.cli") if c.name == "schedules"]
    assert command.inside_agent == "refuse"
    assert not [t for t in points.items("core.mcp_tools") if t.name.startswith("schedules")]


def test_without_the_bridge(tmp_path, monkeypatch):
    booted = boot(tmp_path, monkeypatch, standin=False)
    assert {e.id: e.status for e in booted.report}["schedules"] == "ok"
    assert booted.services.require("schedules.board").status()["source"] is None


def test_the_feed_is_given_to_the_assistant_chat(tmp_path, monkeypatch):
    """assistant-chat does not exist yet: a plugin of that id that defines its point."""
    body = (
        "class Plugin:\n"
        "    id = owner = 'assistant-chat'\n\n"
        "    def register(self, api):\n"
        "        api.points.define('assistant-chat.feed_sources', None, key='id')\n"
    )
    other = plugins.make_tree(tmp_path / "chat", "assistant-chat", body=body)
    booted = boot(tmp_path, monkeypatch, trees=(other, ROOT))
    assert {e.id: e.status for e in booted.report}["schedules"] == "ok", booted.report
    [source] = booted.points.items("assistant-chat.feed_sources")
    assert (source.id, source.label) == ("schedules", "Schedules")
    titles = [item["title"] for item in source.items(0, 20)]
    assert "backup-logs failed" in titles


def test_the_feed_in_the_real_assistant_chat(tmp_path, monkeypatch, chat_tree):
    """The finished plugin takes the source: its feed shows the runs, and they can be seen."""
    booted = boot(tmp_path, monkeypatch, trees=(chat_tree, ROOT))
    report = {e.id: e.status for e in booted.report}
    assert report["schedules"] == report["assistant-chat"] == "ok", booted.report
    feed = booted.services.require("assistant-chat.feed")
    found = feed.read(since=0, limit=500)
    assert {"id": "schedules", "label": "Schedules"} in found["sources"]
    assert found["partial"] == []
    runs = [i for i in found["items"] if i["src"] == "schedules"]
    [failed] = [i for i in runs if i["title"] == "backup-logs failed"]
    assert failed["tone"] == "error" and failed["route"] == "x/schedules" and not failed["seen"]
    feed.mark(ids=[failed["id"]])
    again = feed.read(since=0, limit=500)["items"]
    assert [i["seen"] for i in again if i["id"] == failed["id"]] == [True]


def test_with_the_real_bridge(tmp_path, monkeypatch, bridge_tree, request):
    fake = request.getfixturevalue("fake_bridge")
    fake.area("schedules", "orberad_schedules.testing.fake_schedules")
    fake.area("switch", "orberad_schedules.testing.fake_switch")
    booted = boot(
        tmp_path, monkeypatch, trees=(ROOT, bridge_tree), standin=False, config=fake.config_toml()
    )
    boards = booted.services.require("schedules.board")
    found = boards.board()
    assert len(found["switches"]) == 5 and len(found["schedules"]) == 7
    assert boards.set("backup-logs", False, typed=None)["text"] == "backup-logs is off"
    # the write dropped the cached board
    on = {s["id"]: s["on"] for s in boards.board()["switches"]}
    assert on["backup-logs"] is False


def test_the_settings_are_web_settings_that_count_from_the_next_start():
    assert set(SCHEMA["properties"]) == {"timezone", "feed"}
    assert all(rule["x-restart"] for rule in SCHEMA["properties"].values())
    assert not any(rule.get("x-file-only") for rule in SCHEMA["properties"].values())
    assert values({}) == {"timezone": "UTC", "feed": True}
    assert values({"timezone": "Europe/Paris", "feed": False}) == {
        "timezone": "Europe/Paris",
        "feed": False,
    }
    assert values({"timezone": "Mars/Olympus"})["timezone"] == "UTC"
    assert values({"timezone": "../etc"})["timezone"] == "UTC"


@pytest.mark.parametrize("args", [("--fixture",), ()], ids=["fixture", "real"])
def test_the_web_may_save_both_settings_and_nothing_else(tmp_path, args):
    home = plugins.home_with(ROOT, tmp_path / "settings")
    env = {"ORBERAD_HOME": str(home), "ORBERAD_CONTRIB": STANDIN}
    with web.ServerProcess(*args, env=env) as server:
        http = web.pair(server.url, server.pair_link)

        def save(found: dict) -> int:
            body = {"via": "click", "owner": "schedules", "values": found}
            return http.post("/api/settings", body).status

        assert save({"timezone": "Europe/Paris", "feed": False}) == 200
        assert save({"command": ["x"]}) == 400


def test_the_readme_names_every_setting_and_its_pictures_are_there():
    text = (ROOT / "README.md").read_text("utf-8")
    assert not [key for key in SCHEMA["properties"] if f"| `{key}` |" not in text]
    pictures = re.findall(r"docs/screenshots/[a-z-]+\.png", text)
    assert pictures and all((ROOT / name).is_file() for name in pictures)


def test_the_browser_code_is_whole(tmp_path, monkeypatch):
    """The bundle core serves names files that are there, and every import of them too."""
    booted = boot(tmp_path, monkeypatch)
    [bundle] = [b for b in booted.points.items("core.assets") if b.owner == "schedules"]
    static = Path(bundle.directory)
    assert all((static / name).is_file() for name in (*bundle.entries, *bundle.css))
    for script in static.rglob("*.js"):
        for target in re.findall(r"(?:from |import\()'(\.[^']+)'", script.read_text("utf-8")):
            assert (script.parent / target).is_file(), (script.name, target)
