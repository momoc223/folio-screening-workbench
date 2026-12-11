"""Capture the review handoff in isolated local browser sessions with fictional records."""

import argparse
import io
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from screener.review.accounts import add_user
from screener.storage import Store

MEDIA = Path(__file__).resolve().parents[1] / "docs/media"


def walkthrough(browser, url, password, axe):
    frames = []
    scans = []

    def sign(name):
        context = browser.new_context(
            viewport={"width": 1280, "height": 900}, bypass_csp=bool(axe)
        )
        page = context.new_page()
        page.goto(url + "/login")
        page.get_by_label("Username").fill(name)
        page.get_by_label("Password").fill(password)
        page.get_by_role("button", name="Sign in", exact=True).click()
        return page

    def check(page, state):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (
            state
        )
        if axe:
            page.evaluate(axe)
            report = page.evaluate(
                """async()=>{const r=await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22a','wcag22aa']}});return {violations:r.violations.map(i=>i.id),incomplete:r.incomplete.map(i=>({id:i.id,nodes:i.nodes.map(n=>n.target)}))}}"""
            )
            scans.append({"state": state, **report})

    def frame(page, name):
        shot = page.screenshot()
        (MEDIA / (name + ".png")).write_bytes(shot)
        with Image.open(io.BytesIO(shot)) as im:
            frames.append(
                im.convert("RGB").resize((960, 675), Image.Resampling.LANCZOS)
            )

    ana = sign("analyst.demo")
    rev = sign("reviewer.demo")
    ana.get_by_label("Vessel", exact=True).check()
    ana.get_by_label("Name", exact=True).fill("Northglass Dawn")
    ana.get_by_label("Customer reference").fill("TRADE-014")
    ana.get_by_role("button", name="Screen name", exact=True).click()
    ana.get_by_role("link", name="Review queue", exact=True).click()
    check(ana, "Analyst queue")
    frame(ana, "review-queue")
    ana.get_by_role("link", name="Cobalt Meridian").click()
    check(ana, "Open alert")
    frame(ana, "review-evidence")
    ana.get_by_text("Change assignment", exact=True).click()
    ana.get_by_label("Assignee", exact=True).select_option("analyst.demo")
    ana.get_by_role("button", name="Save assignment").click()
    ana.get_by_role("button", name="Open case").click()
    ana.get_by_label("Decision", exact=True).select_option("False positive")
    ana.get_by_label("Reason for decision").fill(
        "The customer file identifies a different vessel. The submitted name was a historical alias."
    )
    ana.get_by_role("heading", name="Record a decision").evaluate(
        "el=>el.scrollIntoView()"
    )
    check(ana, "Analyst decision")
    frame(ana, "review-decision")
    ana.get_by_role("button", name="Submit for approval").click()
    rev.get_by_role("link", name="Review queue", exact=True).click()
    rev.get_by_label("Status", exact=True).select_option("Pending approval")
    rev.get_by_role("button", name="Apply filters").click()
    rev.get_by_role("link", name="Cobalt Meridian").click()
    rev.get_by_role("heading", name="Recorded decision").evaluate(
        "el=>el.scrollIntoView()"
    )
    check(rev, "Reviewer proposal")
    frame(rev, "review-approval")
    rev.get_by_role("button", name="Approve decision").click()
    rev.get_by_role("heading", name="Recorded decision").evaluate(
        "el=>el.scrollIntoView()"
    )
    expect(rev.get_by_text("Approved by reviewer.demo", exact=False)).to_be_visible()
    check(rev, "Final decision")
    frame(rev, "review-final")
    for fmt in ("PDF", "Excel"):
        with rev.expect_download() as transfer:
            rev.get_by_role("link", name="Download case " + fmt).click()
        assert not transfer.value.failure()
    rev.get_by_text("Suppress repeat referrals", exact=True).click()
    rev.get_by_label("Reason for suppression").fill(
        "Reviewed customer and list record."
    )
    from datetime import date, timedelta

    rev.get_by_label("Expiry date", exact=False).fill(
        (date.today() + timedelta(days=30)).isoformat()
    )
    rev.get_by_role("button", name="Save suppression").click()
    ana.goto(url + "/")
    ana.get_by_label("Vessel", exact=True).check()
    ana.get_by_label("Name", exact=True).fill("Northglass Dawn")
    ana.get_by_label("Customer reference").fill("TRADE-014")
    ana.get_by_role("button", name="Screen name", exact=True).click()
    expect(ana.get_by_role("link", name="Suppressed", exact=False)).to_be_visible()
    audit = sign("auditor.demo")
    audit.get_by_role("link", name="Admin", exact=True).click()
    audit.get_by_role("link", name="Audit log").click()
    audit.get_by_label("Event", exact=True).select_option("decision.approved")
    audit.get_by_role("button", name="Apply filters").click()
    check(audit, "Auditor filtered log")
    rev.set_viewport_size({"width": 320, "height": 760})
    rev.get_by_role("button", name="Dark mode").click()
    check(rev, "Case at 320px in dark mode")
    frames[0].save(
        MEDIA / "review-demo.gif",
        save_all=True,
        append_images=frames[1:],
        duration=[1800, 2200, 2200, 2000, 2200],
        loop=0,
    )
    print(json.dumps(scans, indent=2))
    assert all(not r["violations"] for r in scans), scans


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--axe", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        store = Store(directory)
        store.initialize()
        password = secrets.token_urlsafe(24)
        with store.connect(write=True) as db:
            for role in ("Analyst", "Reviewer", "Auditor"):
                add_user(db, "Fixture", role.lower() + ".demo", role, password)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        server = subprocess.Popen(
            [sys.executable, "-m", "screener.cli", "serve", "--port", str(port)],
            env={**os.environ, "SCREENING_HOME": directory},
            stdout=subprocess.DEVNULL,
        )
        try:
            for _ in range(100):
                try:
                    with urlopen(url + "/health", timeout=1):
                        break
                except OSError:
                    time.sleep(0.1)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
                walkthrough(
                    browser, url, password, args.axe.read_text() if args.axe else ""
                )
                browser.close()
        finally:
            server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    main()
