"""Real Chromium smoke test for the static preview and optionally deployed GitHub Pages.

Run:
  pip install playwright
  python -m playwright install chromium
  python tests/verify_web_in_browser.py
  python tests/verify_web_in_browser.py --url https://zevazakiah.github.io/StudySpot/

Screenshots go to reports/browser/ and contain UI, not private user media.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

PROJECT = Path(__file__).resolve().parents[1]
DOCS = PROJECT.parent / "docs"
REPORTS = PROJECT / "reports" / "browser"


def run_checks(url: str, *, live: bool) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
        for label, width, height in (("mobile", 390, 844), ("desktop", 1366, 900)):
            context = browser.new_context(viewport={"width": width, "height": height}, service_workers="block")
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            # Avoid failures from unrelated third-party map and photo domains.
            # The page UI and linked photo destinations are what this smoke test verifies.
            page.route("https://maps.google.com/**", lambda route: route.abort())
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            page.locator(".place-card").first.wait_for(timeout=45000)
            assert page.title() == "StudySpot"
            assert page.locator(".place-card").count() == 60
            assert page.locator(".gallery-action").count() == 60
            assert page.locator(".place-card .brand-tile").count() == 60
            assert page.locator(".place-card .brand-logo[src*=venue-photos]").count() == 0
            assert page.locator(".place-card .venue-cover").count() == 0
            assert page.locator("#search").count() == 1
            assert page.locator("#area").count() == 1
            assert page.locator("#saved-toggle").is_visible()
            assert page.locator("#list-view").get_attribute("aria-pressed") == "true"
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "Horizontal page overflow"
            page.screenshot(path=str(REPORTS / f"{'published' if live else 'preview'}-{label}-list.png"), full_page=False)

            page.locator("#search").fill("Lokale")
            assert page.locator(".place-card").count() == 1
            assert page.locator(".gallery-action").count() == 1
            page.locator(".gallery-action").first.click()
            page.locator("#detail").wait_for(state="visible")
            assert "Lokale" in page.locator("#detail-title").inner_text()
            assert page.locator(".venue-cover").count() == 1 or "Photo unavailable." in page.locator("#detail-content").inner_text()
            detail = page.locator("#detail-content").inner_text()
            assert "Research notes" not in detail and "Popular Times" not in detail
            assert "Photo:" not in detail and "Sumber foto" not in detail
            assert page.locator(".brand-source-link, .photo-source-link").count() == 0
            assert page.get_by_role("link", name="Open in Google Maps ↗").count() == 1
            page.screenshot(path=str(REPORTS / f"{'published' if live else 'preview'}-{label}-detail.png"), full_page=False)
            page.locator("#close").click()

            page.locator("#search").fill("WARJON")
            assert page.locator(".brand-tile").count() == 1
            page.locator(".place-card").first.click()
            page.locator(".venue-cover").wait_for()
            assert page.locator(".venue-cover").evaluate("(img)=>img.decode().then(()=>img.naturalWidth>0)")
            page.locator("#close").click()
            page.locator("#search").fill("")
            page.locator(".place-card").first.wait_for()
            assert page.locator(".place-card").count() == 60
            page.locator(".action-save").first.click()
            assert page.locator("#saved-toggle").inner_text().endswith("(1)")
            page.locator("#saved-toggle").click()
            assert page.locator(".place-card").count() == 1
            page.locator("#saved-toggle").click()
            assert page.locator(".place-card").count() == 60
            page.locator(".action-compare").first.click()
            page.locator(".action-compare").nth(1).click()
            assert page.locator("#compare-open").is_enabled()
            page.locator("#compare-open").click()
            assert page.locator("#compare-dialog").is_visible()
            assert page.locator("#compare-content th", has_text="Source").count() == 0
            seats = page.locator("#compare-content tr").filter(has=page.get_by_role("rowheader", name="Available chairs", exact=True))
            assert seats.count() == 1
            assert seats.locator("td").all_inner_texts() == ["Not measured", "Not measured"]
            page.screenshot(path=str(REPORTS / f"{'published' if live else 'preview'}-{label}-compare.png"), full_page=False)
            page.locator("#compare-close").click()
            page.locator("#compare-clear").click()

            page.locator("#map-view").click()
            assert page.locator("#map-panel").is_visible()
            assert page.locator("#places").is_hidden()
            page.locator("#list-view").click()
            page.locator("#theme").click()
            assert page.locator("html").get_attribute("data-theme") == "dark"

            page.locator("#search").fill("no-such-venue-999")
            assert page.locator(".place-card").count() == 0
            assert page.locator("#places .empty").is_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "Mobile overflow after interactions"
            assert not errors, f"{label} Javascript errors: {errors}"
            print(f"PASS {label}: 60 venues, photo links, detail, save, compare, map, theme, empty state, no overflow or JS errors", flush=True)
            context.close()
        browser.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", help="Published site URL, otherwise serves docs/ locally")
    args = parser.parse_args()
    if args.url:
        run_checks(args.url, live=True)
    else:
        class QuietHandler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

        handler = functools.partial(QuietHandler, directory=str(DOCS))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            run_checks(f"http://127.0.0.1:{server.server_port}/", live=False)
        finally:
            server.shutdown()
            thread.join(timeout=5)


if __name__ == "__main__":
    main()
