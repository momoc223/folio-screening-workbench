"""Capture the final interface using isolated demo identities on loopback."""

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
from playwright.sync_api import sync_playwright
from screener.review.accounts import add_user
from screener.storage import Store

MEDIA = Path(__file__).resolve().parents[1] / "docs/media"


def capture(browser, url, password):
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.goto(url + "/login")
    page.get_by_label("Username").fill("demo.admin")
    page.get_by_label("Password").fill(password)
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.get_by_role("link", name="Screen a name").click()
    frames = []

    def frame(label):
        path = MEDIA / ("final-" + label + ".png")
        page.screenshot(path=path)
        with Image.open(path) as img:
            frames.append(
                img.convert("RGB").resize((960, 675), Image.Resampling.LANCZOS)
            )

    for width in (1024, 1280, 1366, 1440, 1920):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.locator("nav").evaluate(
            """n=>n.scrollWidth<=n.clientWidth && new Set([...n.querySelectorAll("a")].map(a=>a.offsetTop)).size===1"""
        ), width
    page.set_viewport_size({"width": 1280, "height": 900})
    page.get_by_label("Vessel", exact=True).check()
    page.get_by_label("Name", exact=True).fill("Northglass Dawn")
    page.get_by_label("Customer reference").fill("TRADE-014")
    page.get_by_label("Dow Jones Risk").check()
    page.evaluate("scrollTo(0,0)")
    frame("search")
    page.get_by_role("button", name="Screen name", exact=True).click()
    assert "Records linked by identifier" in page.locator("main").inner_text()
    frame("results")
    page.get_by_role("link", name="Open · Alert", exact=False).last.click()
    page.get_by_role("button", name="Open case", exact=True).click()
    assert "Linked provider evidence" in page.locator("main").inner_text()
    frame("case")
    page.get_by_label("Decision", exact=True).select_option("Escalate")
    page.get_by_label("Reason for decision").fill(
        "The IMO agrees across both records. Review the current operator and ownership file."
    )
    page.get_by_role("button", name="Submit for approval").click()
    page.get_by_role("link", name="Review queue", exact=True).first.click()
    frame("queue")
    page.get_by_role("link", name="Admin", exact=True).click()
    frame("admin")
    frames[0].save(
        MEDIA / "folio-demo.gif",
        save_all=True,
        append_images=frames[1:],
        duration=2400,
        loop=0,
    )
    print("Captured five screens. Navigation fit all tested desktop widths.")


def main():
    os.environ["FOLIO_DATABASE_BACKEND"] = "sqlite"
    for key in ("FOLIO_SECURE_COOKIE", "FOLIO_PUBLIC_ORIGIN", "FOLIO_OIDC_ISSUER"):
        os.environ.pop(key, None)
    with tempfile.TemporaryDirectory() as directory:
        store = Store(directory)
        store.initialize()
        password = secrets.token_urlsafe(24)
        with store.connect(write=True) as db:
            add_user(db, "Fixture", "demo.admin", "Admin", password)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        server = subprocess.Popen(
            [sys.executable, "-m", "screener.cli", "serve", "--port", str(port)],
            env={**os.environ, "SCREENING_HOME": directory, "FOLIO_DJ_MODE": "mock"},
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
                capture(browser, url, password)
                browser.close()
        finally:
            server.terminate()
            server.wait(timeout=20)


if __name__ == "__main__":
    main()
