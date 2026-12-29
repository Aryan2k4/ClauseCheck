"""Browser contract for the public desk. Set CC_DEMO_URL to check a deployed copy."""

import os
import socket
from contextlib import contextmanager
from pathlib import Path
from threading import Thread
from time import monotonic, sleep

import uvicorn
from playwright.sync_api import expect, sync_playwright


@contextmanager
def running():
    if url := os.getenv("CC_DEMO_URL"):
        yield url
        return
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config("public_demo.app:app", access_log=False))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            until = monotonic() + 75
            while not server.started:
                if not thread.is_alive() or monotonic() > until:
                    raise RuntimeError("The demo did not start")
                sleep(0.2)
            yield f"http://127.0.0.1:{port}/"
        finally:
            server.should_exit = True
            thread.join(10)


def exercise(browser, base, width):
    errors = []
    p = browser.new_page(viewport={"width": width, "height": 900}, color_scheme="light")
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.set_default_timeout(60000 if os.getenv("CC_DEMO_URL") else 12000)
    p.goto(base, wait_until="domcontentloaded", timeout=120000)
    p.locator("#library button").first.wait_for()
    find = p.get_by_role("searchbox")
    find.fill("camera")
    expect(p.locator("#library button:visible")).to_have_count(1)
    find.fill("zzz-no-match")
    expect(p.locator("#library button:visible")).to_have_count(0)
    find.fill("")
    p.locator("#examples button").first.click()
    p.locator("#answer article").nth(1).wait_for()
    expect(p.locator("#answer .topic")).to_have_count(2)
    p.locator(".trace summary").first.click()
    expect(p.locator(".trace").first).to_contain_text("Cited in this answer")
    expect(p.locator(".trace").first).to_contain_text("TF-IDF")
    p.locator(".citation").first.click()
    p.locator("dialog .revision summary").click()
    p.locator("dialog ins").wait_for()
    expect(p.locator("dialog ins")).to_have_text("21")
    expect(p.locator("dialog del")).to_have_text("14")
    if output := os.getenv("CC_DEMO_SCREEN_DIR"):
        p.screenshot(path=str(Path(output, f"revision-{width}.png")))
    p.keyboard.press("Escape")
    with p.expect_download() as dl:
        p.get_by_role("button", name="Save answer and citations").click()
    content = Path(dl.value.path()).read_text(encoding="utf-8")
    assert all(x in content for x in ["Library Guide", "21 days", "3 days", "Equipment Guide"])
    assert "token" not in content
    if output:
        p.screenshot(path=str(Path(output, f"demo-{width}.png")), full_page=True)
    p.locator(".topic").first.click()
    expect(p.locator("#context")).to_contain_text("library book")
    p.locator("#q").fill("Can I renew it?")
    p.locator(".submit").click()
    p.locator(".quote").filter(has_text="once").wait_for()
    expect(p.locator("#context")).not_to_be_visible()
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    p.close()
    print(f"PASS {width}px: search, mixed question, evidence, revisions, export, follow-up")


if __name__ == "__main__":
    with running() as base, sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, channel=os.getenv("CC_BROWSER") or None)
        try:
            for width in (1280, 390):
                exercise(browser, base, width)
        finally:
            browser.close()
