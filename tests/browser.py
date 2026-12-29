"""Isolated HTTPS browser test. Supports a second run against a fresh Compose project."""

import os
import secrets
import socket
import ssl
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


@contextmanager
def running(folder):
    if os.getenv("CC_E2E_URL"):
        yield os.environ["CC_E2E_URL"], os.environ["CC_E2E_EMAIL"], os.environ["CC_E2E_PASSWORD"]
        return
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"https://127.0.0.1:{port}"
    secret = secrets.token_urlsafe(24)
    env = {
        **os.environ,
        "CC_PORT": str(port),
        "CC_HOST": "127.0.0.1",
        "CC_DATA": folder,
        "CC_DATABASE_URL": "sqlite:///" + (Path(folder) / "e2e.db").as_posix(),
        "CC_ORIGIN": base,
        "CC_ADMIN_EMAIL": "root@example.test",
        "CC_ADMIN_PASSWORD": secret,
        "CC_SEED_DEMO": "1",
        "CC_REDIS_URL": "",
    }
    from threading import Thread
    from unittest.mock import patch

    import uvicorn

    from clausecheck.api import create_app
    from clausecheck.config import Settings
    from run_local import certificate

    with patch.dict(os.environ, env):
        app = create_app()
        key, cert = certificate(Settings.read())
    server = uvicorn.Server(
        uvicorn.Config(
            app, host="127.0.0.1", port=port, ssl_keyfile=key, ssl_certfile=cert, access_log=False
        )
    )
    proc = Thread(target=server.run, daemon=True)
    proc.start()
    try:
        for _ in range(120):
            if not proc.is_alive():
                raise RuntimeError("Local server exited prematurely.")
            try:
                if Path(folder, "local.crt").exists():
                    with urllib.request.urlopen(
                        base + "/api/health",
                        context=ssl.create_default_context(cafile=str(Path(folder, "local.crt"))),
                        timeout=1,
                    ) as r:
                        if r.status == 200:
                            break
            except OSError:
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError("Local server failed to start.")
        yield base, env["CC_ADMIN_EMAIL"], secret
    finally:
        server.should_exit = True
        proc.join(15)
        assert not proc.is_alive()


def exercise(browser, base, admin, pwd):
    errors = []
    suffix = secrets.token_hex(4)
    email = f"writer{suffix}@example.test"
    learner = f"student{suffix}@example.test"
    loginpass = secrets.token_urlsafe(24)

    def new(mobile=False):
        context = browser.new_context(
            ignore_https_errors=True, viewport={"width": 390 if mobile else 1340, "height": 900}
        )
        p = context.new_page()
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("dialog", lambda d: d.accept())
        p.set_default_timeout(12000)
        p.goto(base + "/")
        return p

    def button(p, label):
        return p.get_by_role("button", name=label, exact=True)

    def link(p, label):
        p.get_by_role("link", name=label, exact=True).click()

    def sign(p, address, password=loginpass, register=False):
        if register:
            button(p, "Register").click()
            expect(p.get_by_role("heading", name="Create a student account")).to_be_visible()
            p.get_by_label("Email address").fill(address)
            p.get_by_label("Password", exact=True).fill(password)
            button(p, "Create a student account").click()
            expect(p.get_by_text("Account created.", exact=False)).to_be_visible()
        p.get_by_label("Email address").fill(address)
        p.get_by_label("Password", exact=True).fill(password)
        button(p, "Sign in").click()
        expect(p.get_by_role("heading", name="Ask a policy question")).to_be_visible()

    def snap(p, name):
        assert p.evaluate("document.documentElement.scrollWidth<=window.innerWidth"), name
        if os.getenv("CC_SCREEN_DIR"):
            p.screenshot(path=str(Path(os.environ["CC_SCREEN_DIR"], name + ".png")), full_page=True)

    writer = new()
    sign(writer, email, register=True)
    button(writer, "Sign out").click()
    expect(button(writer, "Sign in")).to_be_visible()
    root = new()
    sign(root, admin, pwd)
    link(root, "Users")
    item = root.locator("section").filter(has_text=email)
    item.get_by_label("Role").select_option("policy_manager")
    button(item, "Save access").click()
    expect(root.get_by_text("Access updated.")).to_be_visible()
    link(root, "Audit log")
    expect(root.get_by_text("access.policy_manager", exact=True)).to_be_visible()
    sign(writer, email)
    student = new(True)
    sign(student, learner, register=True)
    expect(student.get_by_text("Try a question")).to_be_visible()
    snap(student, "mobile")
    assert not student.get_by_role("link", name="Users").count()

    def ask(p, q):
        p.locator("textarea[name=question]").fill(q)
        button(p, "Ask question").click()
        expect(p.locator(".answer h2").first).to_be_visible()
        expect(p.locator(".answer").get_by_text(q, exact=True)).to_be_visible()

    ask(student, "How long can I keep a library book?")
    expect(student.locator("blockquote")).to_contain_text("21 days")
    student.get_by_role("button", name="Library Guide · Borrowing", exact=False).first.click()
    expect(student.locator("dialog")).to_be_visible()
    student.keyboard.press("Escape")
    button(student, "Helpful").click()
    expect(student.get_by_text("Rating saved", exact=False)).to_be_visible()
    student.get_by_label("Use my previous", exact=False).check()
    ask(student, "Can I renew it?")
    expect(student.locator("blockquote")).to_contain_text("once")
    ask(student, "What is the price of a campus bus pass?")
    student.locator("summary").filter(has_text="Escalate").click()
    student.get_by_label("What needs checking?").fill("Please confirm the fare.")
    button(student, "Send request").click()
    expect(student.get_by_text("Your request has been sent.")).to_be_visible()
    link(writer, "Escalations")
    writer.get_by_label("Response to student").first.fill("Please confirm at the transport office.")
    button(writer, "Respond and resolve").first.click()
    expect(writer.get_by_text("Response sent.")).to_be_visible()
    link(student, "Notifications")
    expect(student.get_by_text("Please confirm at the transport office.")).to_be_visible()
    button(student, "Mark as read").click()
    expect(student.get_by_text("Read", exact=True)).to_be_visible()
    link(student, "History")
    expect(student.get_by_role("button", name="Can I renew it?")).to_be_visible()
    button(student, "Dark mode").click()
    snap(student, "mobile-dark")
    link(writer, "Feedback")
    expect(writer.get_by_text("How long can I keep a library book?")).to_be_visible()
    link(writer, "Documents")
    writer.get_by_text("Upload a revision").click()
    writer.get_by_label("Document name").fill("Robotics Club " + suffix)
    section = "Soldering room " + suffix
    writer.get_by_label("Section", exact=True).fill(section)
    writer.locator("input[type=file]").set_input_files(
        {
            "name": "room.txt",
            "mimeType": "text/plain",
            "buffer": b"The soldering room opens at 11 AM every Friday.",
        }
    )
    button(writer, "Upload for processing").click()
    expect(writer.locator(".badge").filter(has_text="Draft").first).to_be_visible(timeout=30000)
    writer.get_by_role("button", name=section, exact=False).first.click()
    button(writer, "Submit for review").click()
    expect(writer.get_by_text("Status updated to review.")).to_be_visible()
    link(writer, "Review queue")
    writer.get_by_role("button", name=section, exact=False).first.click()
    button(writer, "Publish revision").click()
    expect(writer.get_by_text("Status updated to published.")).to_be_visible()
    link(student, "Sources")
    student.get_by_label("Search policies").fill(suffix)
    button(student, "Search").click()
    student.get_by_role("button", name=section, exact=False).first.click()
    expect(student.locator("dialog")).to_contain_text("11 AM")
    student.keyboard.press("Escape")
    link(root, "Evaluation")
    expect(root.get_by_text("passed", exact=False).first).to_be_visible()
    link(root, "Ask")
    ask(root, "How do I renew it? Where can I book a room for group study?")
    expect(root.locator(".answer").get_by_text("Which item or policy do you mean?")).to_be_visible()
    snap(root, "desktop")
    button(root, "Student Services · Scholarship renewal").click()
    expect(root.locator(".answer").get_by_text("15 August", exact=False).first).to_be_visible()
    expect(root.locator(".answer").get_by_text("Each booking lasts", exact=False).first).to_be_visible()
    ask(root, "<svg onload=alert(1)> What can I borrow?")
    assert root.locator(".answer svg").count() == 0

    link(root, "Account")
    expect(button(root, "Change password")).to_be_visible()
    assert not errors, errors
    print(
        "PASS: three roles, registration, login, logout, sources, context, voting, escalation, inbox, publishing, audit, evaluation, keyboard and mobile"
    )


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as folder,
        running(folder) as cfg,
        sync_playwright() as playwright,
    ):
        browser = playwright.chromium.launch(headless=True, channel=os.getenv("CC_BROWSER") or None)
        try:
            exercise(browser, *cfg)
        finally:
            browser.close()
