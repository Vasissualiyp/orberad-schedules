"""The Schedules page at 1440x900 and 390x844, light and dark."""

from __future__ import annotations

import re

import pytest
import ui
from playwright.sync_api import expect

from process_helpers import wait_for


def test_board_groups_and_lines(server, desktop):
    page = desktop
    page.keyboard.press("g")
    page.keyboard.press("Shift+S")
    expect(ui.row(page, "backup-logs")).to_be_visible()
    expect(page.locator(".sc-group h2")).to_have_text(
        ["Code", "Site", "Reading", "Shopping", "Backups", "Other"]
    )
    logs = ui.row(page, "backup-logs")
    expect(logs).to_contain_text(
        re.compile(r"04:15 daily \(Europe/Paris\) · next in .+ · last failed .+ ago")
    )
    expect(ui.row(page, "rss-fetch")).to_contain_text(re.compile(r"next in .+ · last ok"))
    # the browser keeps UTC: a schedule in UTC names no zone, nor one that does not run by the clock
    expect(ui.row(page, "price-watch")).to_contain_text(re.compile(r"^.*every 3 h · next in"))
    expect(ui.row(page, "price-watch")).not_to_contain_text("(UTC)")
    expect(ui.row(page, "rss-fetch")).not_to_contain_text("(")
    expect(ui.row(page, "deploy-staging")).to_contain_text("needs confirmation")
    expect(ui.row(page, "timer-sync")).to_contain_text("hourly timer")
    expect(ui.toggle(page, "timer-sync")).to_have_count(0)
    expect(page.get_by_test_id("sc-asof")).to_contain_text(re.compile(r"^as of \d\d:\d\d$"))
    chip = ui.row(page, "pr-review").get_by_test_id("sc-agent")
    expect(chip).to_have_text("yesterday-review")
    ui.shot(page, "page-desktop-light")
    chip.click()
    page.wait_for_url(re.compile(r"/app/agents/box1/"))


def test_toggle_off_with_confirm(server, desktop):
    page = ui.schedules(desktop, server.url)
    expect(ui.toggle(page, "backup-logs")).to_be_checked()
    ui.toggle(page, "backup-logs").click()
    expect(ui.sheet(page)).to_contain_text("Turn off backup-logs?")
    expect(ui.sheet(page)).to_contain_text("Copy new logs")
    ui.shot(page, "confirm-desktop-light")
    page.get_by_test_id("sc-confirm-ok").click()
    ui.toast(page, "backup-logs is off")
    expect(ui.row(page, "backup-logs")).to_have_attribute("data-on", "false")
    expect(ui.toggle(page, "backup-logs")).not_to_be_checked()
    assert server.calls("switch.set") == [{"id": "backup-logs", "on": False}]


def test_cancel_changes_nothing(server, desktop):
    page = ui.schedules(desktop, server.url)
    ui.toggle(page, "backup-logs").click()
    page.get_by_test_id("sc-confirm-cancel").click()
    expect(ui.sheet(page)).to_have_count(0)
    expect(ui.toggle(page, "backup-logs")).to_be_checked()
    ui.toggle(page, "rss-fetch").click()
    page.keyboard.press("Escape")
    expect(ui.sheet(page)).to_have_count(0)
    expect(ui.toggle(page, "rss-fetch")).to_be_checked()
    assert server.calls("switch.set") == []


def test_guarded_needs_typed_name(server, desktop):
    page = ui.schedules(desktop, server.url)
    ui.toggle(page, "deploy-staging").click()
    ok = page.get_by_test_id("sc-confirm-ok")
    expect(ui.sheet(page)).to_contain_text("Type deploy-staging to turn it on.")
    expect(ok).to_be_disabled()
    page.get_by_test_id("sc-typed").fill("deploy")
    expect(ok).to_be_disabled()
    ui.shot(page, "guarded-desktop-light")
    page.get_by_test_id("sc-typed").fill("deploy-staging")
    expect(ok).to_be_enabled()
    ok.click()
    expect(ui.row(page, "deploy-staging")).to_have_attribute("data-on", "true")
    assert server.calls("switch.set") == [{"id": "deploy-staging", "on": True}]


def test_runs_sheet(server, desktop):
    page = ui.schedules(desktop, server.url)
    ui.row(page, "pr-review").locator(".sc-open").click()
    runs = page.get_by_test_id("sc-run")
    expect(runs).to_have_count(1)
    expect(runs.get_by_test_id("sc-agent")).to_have_text("yesterday-review")
    expect(ui.sheet(page)).to_contain_text("No upcoming runs known.")
    page.keyboard.press("Escape")
    ui.row(page, "rss-fetch").locator(".sc-open").click()
    expect(page.get_by_test_id("sc-run")).to_have_count(8)
    expect(page.get_by_test_id("sc-next").locator("li")).to_have_count(10)
    expect(page.get_by_test_id("sc-zone")).to_have_count(0)
    ui.shot(page, "runs-desktop-light")
    page.keyboard.press("Escape")
    ui.row(page, "backup-logs").locator(".sc-open").click()
    expect(page.get_by_test_id("sc-zone")).to_have_text(
        "In your time zone (UTC). The schedule follows Europe/Paris time."
    )
    # 04:15 in Paris is 02:15 here in summer, 03:15 in winter
    expect(page.get_by_test_id("sc-next").locator("li").first).to_contain_text(
        re.compile(r"0[23]:15 \(in ")
    )
    page.keyboard.press("Escape")
    ui.row(page, "timer-sync").locator(".sc-open").click()
    detail = page.get_by_test_id("sc-run").locator(".sc-run-detail")
    expect(detail).to_contain_text("<b>bold</b>")  # markup stays text
    assert page.locator(".sc-runsheet b").count() == 0
    ui.no_sideways_scroll(page)


def test_a_slow_answer_never_stands_under_another_title(server, desktop):
    page = ui.schedules(desktop, server.url)
    ui.row(page, "rss-fetch").locator(".sc-open").click()
    expect(page.get_by_test_id("sc-run")).to_have_count(8)
    page.keyboard.press("Escape")
    server.mode("schedules.runs", "slow:2")
    ui.row(page, "backup-logs").locator(".sc-open").click()
    expect(ui.sheet(page).locator(".sheet-title")).to_have_text("backup-logs")
    expect(ui.sheet(page)).to_contain_text("Loading…")
    expect(page.get_by_test_id("sc-run")).to_have_count(0)
    expect(page.get_by_test_id("sc-run")).to_have_count(2)


def test_a_failed_load_is_not_an_empty_one(server, desktop):
    page = desktop
    page.watch.allow("503")
    server.mode("*", "fail:unavailable")
    page.goto(server.url + "app/x/schedules")
    error = page.get_by_test_id("sc-error")
    expect(error).to_contain_text("Your assistant cannot be reached right now.")
    expect(page.get_by_test_id("sc-none")).to_have_count(0)
    ui.shot(page, "unreachable-desktop-light")
    server.mode("*", "ok")
    page.get_by_test_id("sc-retry").click()
    expect(ui.row(page, "backup-logs")).to_be_visible()
    # later the answers are old ones, and say so
    server.mode("*", "fail:unavailable")
    page.get_by_test_id("sc-refresh").click()
    expect(page.get_by_test_id("sc-asof")).to_contain_text("out of date since")
    expect(ui.toggle(page, "backup-logs")).to_be_disabled()
    ui.row(page, "backup-logs").locator(".sc-open").click()
    expect(page.get_by_test_id("sc-runs-error")).to_contain_text("cannot be reached")
    expect(ui.sheet(page)).not_to_contain_text("No runs")


def test_a_reload_that_fails_keeps_what_was_there(server, desktop):
    page = ui.schedules(desktop, server.url)
    page.watch.allow("503")
    page.route("**/api/x/schedules/board*", lambda route: route.fulfill(status=503, json={}))
    page.get_by_test_id("sc-refresh").click()
    expect(page.get_by_test_id("sc-reload-error")).to_contain_text("Could not reload")
    expect(ui.row(page, "backup-logs")).to_be_visible()


@pytest.mark.parametrize("server", ["switch"], indirect=True)
def test_no_source(server, desktop):
    page = desktop
    page.goto(server.url + "app/x/schedules")
    expect(page.get_by_test_id("sc-nosource")).to_have_text(
        "Your assistant does not report schedules."
    )
    expect(page.locator(".toast")).to_have_count(0)
    expect(page.get_by_test_id("sc-refresh")).to_be_hidden()  # the quiet line stands alone
    ui.shot(page, "nosource-desktop-light")


@pytest.mark.parametrize("server", ["schedules"], indirect=True)
def test_without_switching_the_toggles_are_disabled(server, desktop):
    page = ui.schedules(desktop, server.url)
    expect(ui.toggle(page, "backup-logs")).to_be_disabled()
    expect(ui.toggle(page, "backup-logs")).to_have_attribute(
        "title", "your assistant does not offer switching"
    )


def test_keys(server, desktop):
    page = ui.schedules(desktop, server.url)
    page.keyboard.press("j")
    expect(ui.row(page, "pr-review")).to_have_class(re.compile("sc-sel"))
    page.keyboard.press("j")
    page.keyboard.press("k")
    page.keyboard.press("Enter")
    expect(ui.sheet(page).locator(".sheet-title")).to_have_text("pr-review")
    page.keyboard.press("Escape")
    expect(ui.sheet(page)).to_have_count(0)
    page.keyboard.press("Space")
    expect(ui.sheet(page)).to_contain_text("Turn on pr-review?")
    page.get_by_test_id("sc-confirm-ok").click()
    expect(ui.row(page, "pr-review")).to_have_attribute("data-on", "true")
    before = len(server.calls("schedules.list"))
    page.keyboard.press("r")
    wait_for(lambda: len(server.calls("schedules.list")) > before)


def test_two_devices_see_the_change(server, desktop):
    one = ui.schedules(desktop, server.url)
    with ui.opened(server.link(), ui.PHONE) as two:
        ui.schedules(two, server.url)
        ui.toggle(one, "price-watch").click()
        one.get_by_test_id("sc-confirm-ok").click()
        expect(ui.row(two, "price-watch")).to_have_attribute("data-on", "false")


def test_viewer_gets_nothing(server):
    with ui.opened(server.link(viewer=True), ui.DESKTOP) as page:
        page.watch.allow("403")
        expect(page.locator('a[href$="/app/x/schedules"]')).to_have_count(0)
        page.goto(server.url + "app/x/schedules")
        expect(page.locator(".rail")).to_be_visible()
        expect(page.get_by_test_id("schedules-page")).to_have_count(0)
        status = page.evaluate("fetch('/api/x/schedules/board').then((reply) => reply.status)")
        assert status == 403


def test_phone_layout(server, phone):
    page = ui.schedules(phone, server.url)
    ui.no_sideways_scroll(page)
    for found in page.locator(".sc-row").all():
        assert found.bounding_box()["height"] >= 44
    assert ui.small_targets(page, ".sc") == []
    ui.shot(page, "page-phone-light")
    ui.row(page, "deploy-staging").scroll_into_view_if_needed()
    ui.toggle(page, "deploy-staging").click()
    page.wait_for_function(  # the sheet has slid up
        "() => Math.abs(document.querySelector('dialog.sheet[open]')"
        ".getBoundingClientRect().bottom - innerHeight) <= 1"
    )
    box = ui.sheet(page).bounding_box()
    assert box["x"] == 0 and box["width"] == 390
    assert ui.small_targets(page, "dialog.sheet[open]") == []
    ui.shot(page, "guarded-phone-light")
    page.get_by_test_id("sc-confirm-cancel").click()
    ui.row(page, "pr-review").locator(".sc-open").click()
    expect(page.get_by_test_id("sc-run")).to_have_count(1)
    assert ui.small_targets(page, "dialog.sheet[open]") == []
    ui.no_sideways_scroll(page)
    ui.shot(page, "runs-phone-light")


@pytest.mark.parametrize("size", ["desktop", "phone"])
def test_dark(server, size):
    with ui.opened(server.link(), {"desktop": ui.DESKTOP, "phone": ui.PHONE}[size], "dark") as page:
        ui.schedules(page, server.url)
        ui.shot(page, f"page-{size}-dark")
        ui.row(page, "backup-logs").locator(".sc-open").click()
        expect(page.get_by_test_id("sc-run")).to_have_count(2)
        ui.shot(page, f"runs-{size}-dark")
        page.keyboard.press("Escape")
        ui.row(page, "deploy-staging").scroll_into_view_if_needed()
        ui.toggle(page, "deploy-staging").click()
        page.get_by_test_id("sc-typed").fill("deploy-staging")
        ui.shot(page, f"guarded-{size}-dark")
        ui.no_sideways_scroll(page)
