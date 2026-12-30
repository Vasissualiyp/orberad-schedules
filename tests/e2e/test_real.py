"""The browser on a real server: real backend, real command-bridge with its fake program, real tmux
and the fake agent. Switch off and on with the typed name, two devices, and the chip of an agent
that a run started."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import ui
from orberad.agents import records
from orberad.testing import plugins, web
from playwright.sync_api import expect

from process_helpers import orberad

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def real(bridge_tree, real_tmux_bin, request, tmp_path, monkeypatch):
    fake = request.getfixturevalue("fake_bridge")  # there only with the bridge
    fake.area("schedules", "orberad_schedules.testing.fake_schedules")
    fake.area("switch", "orberad_schedules.testing.fake_switch")
    monkeypatch.setenv("ORBERAD_SCHEDULES_FAKE_NOW", "real")
    fake.env["ORBERAD_SCHEDULES_FAKE_NOW"] = "real"
    home = plugins.home_with([ROOT, bridge_tree], tmp_path / "orberad-real")
    fake.write_config(home)
    env = {"ORBERAD_HOME": str(home)}
    monkeypatch.setenv("ORBERAD_HOME", str(home))
    with web.ServerProcess(env=env) as running:
        try:
            running.http = web.pair(running.url, running.pair_link)
            running.env = env
            yield running
        finally:
            records.context().tmux().kill_server()


def link(server) -> str:
    return server.http.post("/api/pair", {"via": "click"}).json()["link"]


def test_switching_two_devices_and_the_agents_of_a_run(real, tmp_path):
    work = tmp_path / "work"
    work.mkdir()

    with ui.opened(link(real), ui.DESKTOP) as page, ui.opened(link(real), ui.PHONE) as phone:
        ui.schedules(page, real.url)
        ui.schedules(phone, real.url)
        expect(page.get_by_test_id("sc-agent")).to_have_count(0)

        # an agent that a run started appears on its row without a reload
        done = orberad(
            real.env,
            "new",
            "-k",
            "fake",
            "-C",
            str(work),
            "--name",
            "morning-review",
            "--ref",
            "schedules=pr-review:pr-17",
            "hello",
        )
        assert done.returncode == 0, done.stderr
        for device in (page, phone):
            chip = ui.row(device, "pr-review").get_by_test_id("sc-agent")
            expect(chip).to_have_text("morning-review", timeout=40_000)

        ui.toggle(page, "backup-logs").click()
        page.get_by_test_id("sc-confirm-ok").click()
        ui.toast(page, "backup-logs is off")
        expect(ui.row(phone, "backup-logs")).to_have_attribute("data-on", "false")

        ui.toggle(page, "deploy-staging").click()
        page.get_by_test_id("sc-typed").fill("deploy-staging")
        page.get_by_test_id("sc-confirm-ok").click()
        expect(ui.row(phone, "deploy-staging")).to_have_attribute("data-on", "true")

        # the command line reaches open pages too
        done = orberad(real.env, "schedules", "on", "backup-logs", "--yes")
        assert done.returncode == 0, done.stderr
        expect(ui.row(page, "backup-logs")).to_have_attribute("data-on", "true", timeout=20_000)

        ui.row(page, "pr-review").locator(".sc-open").click()
        expect(page.get_by_test_id("sc-run").get_by_test_id("sc-agent")).to_have_text(
            "morning-review"
        )
        ui.shot(page, "real-runs-desktop-light")
        page.get_by_test_id("sc-run").get_by_test_id("sc-agent").click()
        page.wait_for_url(re.compile(r"/app/agents/"))
        ui.shot(phone, "real-page-phone-light")
