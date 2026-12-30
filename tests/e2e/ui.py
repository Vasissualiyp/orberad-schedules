"""What the browser tests share: the two sizes, a paired page, the checks of a page and the
screenshots."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

from agentctl_core.testing import browser
from playwright.sync_api import Page, expect

DESKTOP = {"viewport": {"width": 1440, "height": 900}}
PHONE = browser.PHONE
SHOTS = Path(__file__).parent / "shots"


@contextmanager
def opened(link: str, size, theme: str = "light"):
    """A paired page; on leaving, it must have reported no error."""
    with browser.browser_page(viewport=size, color_scheme=theme, timezone_id="UTC") as page:
        page.watch = browser.watch_console(page)
        browser.paired_page(None, page, link)
        yield page
        browser.assert_clean(page.watch)


def schedules(page: Page, url: str) -> Page:
    page.goto(url.rstrip("/") + "/app/x/schedules")
    expect(row(page, "backup-logs")).to_be_visible()
    return page


def row(page: Page, name: str):
    return page.get_by_test_id(f"sc-row-{name}")


def toggle(page: Page, name: str):
    return page.get_by_test_id(f"sc-toggle-{name}")


def sheet(page: Page):
    return page.locator("dialog.sheet[open]")


def toast(page: Page, text: str) -> None:
    expect(page.locator(".toast").filter(has_text=text).first).to_be_visible()


def shot(page: Page, name: str) -> None:
    SHOTS.mkdir(exist_ok=True)
    page.mouse.move(0, 0)
    page.screenshot(path=SHOTS / f"{name}.png", animations="disabled")


def no_sideways_scroll(page: Page) -> None:
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    wide = page.evaluate(
        """() => [...document.querySelectorAll('*')]
          .filter((el) => el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0
            && ['auto', 'scroll'].includes(getComputedStyle(el).overflowX)
            && !el.matches('input, textarea'))
          .map((el) => el.className)"""
    )
    assert wide == [], "something scrolls sideways"


def small_targets(page: Page, root: str) -> list[str]:
    """Controls under `root` that a finger would miss (smaller than 44 px either way)."""
    return page.evaluate(
        """(root) => [...document.querySelector(root).querySelectorAll(
            'button, select, input, textarea')]
          .filter((el) => el.getClientRects().length)
          .map((el) => {
            const hit = el.matches('input[type=checkbox]') ? el.closest('label') || el : el;
            const r = hit.getBoundingClientRect();
            return r.width >= 43.5 && r.height >= 43.5 ? '' :
              `${el.tagName} ${el.className} ${el.textContent.trim().slice(0, 20)} `
              + `${Math.round(r.width)}x${Math.round(r.height)}`;
          }).filter(Boolean)""",
        root,
    )
