"""Verify and capture Phase 2 in a disposable local workspace containing fictional data."""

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
from media_session import sign_in
from playwright.sync_api import expect, sync_playwright

from screener.batch.files import spreadsheet

MEDIA = Path(__file__).resolve().parents[1] / "docs" / "media"
TEST_ROWS = [
    ("Customer", "Category", "Birth", "ISO country", "Document"),
    ("Northglass Dawn", "Vessel", "", "PA", "9876543"),
    ("Mohamed Ould El Neri", "Individual", "", "MR", ""),
    ("Sable Quay Logistics", "Organisation", "", "", ""),
    ("Aster Example", "Individual", "", "", ""),
    ("Unverified example", "Individual", "1981-14", "", ""),
]


def run(browser, url, token, axe):
    context = browser.new_context(
        viewport={"width": 1280, "height": 850},
        color_scheme="light",
        bypass_csp=bool(axe),
    )
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    scans = []
    frames = []

    def scan(state):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (
            state
        )
        if axe:
            page.evaluate(axe)
            result = page.evaluate("""async () => {const r=await axe.run(document,{runOnly:{type:'tag',values:
                ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22a','wcag22aa']}});
                return {violations:r.violations.map(v=>[v.id,v.nodes.map(n=>n.target)]),
                        incomplete:r.incomplete.map(v=>v.id)};}""")
            scans.append({"state": state, **result})

    def capture(filename):
        shot = page.screenshot()
        (MEDIA / filename).write_bytes(shot)
        with Image.open(io.BytesIO(shot)) as im:
            frames.append(
                im.convert("RGB").resize((960, 638), Image.Resampling.LANCZOS)
            )

    sign_in(page,url,"demo.admin",token)
    page.goto(url + "/batches")
    scan("Upload")
    page.locator("#file").set_input_files(
        {
            "name": "training-customers.xlsx",
            "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "buffer": spreadsheet("xlsx", TEST_ROWS),
        }
    )
    capture("batch-upload.png")
    page.get_by_role("button", name="Upload and map columns").click()
    if not page.url.endswith("/mapping"):
        raise AssertionError(page.locator("body").inner_text())
    for key, value in {
        "name": "0",
        "kind": "1",
        "dob": "2",
        "country": "3",
        "id_value": "4",
    }.items():
        page.locator("#map-" + key).select_option(value)
    scan("Map columns")
    capture("batch-mapping.png")
    page.get_by_role("button", name="Preview rows").click()
    expect(page.get_by_text("5 input rows · 4 valid · 1 invalid")).to_be_visible()
    scan("Preview with invalid row")
    capture("batch-preview.png")
    page.get_by_role("button", name="Screen 4 valid rows").click()
    page.get_by_role("button", name="Apply filters").wait_for()
    expect(page.locator("#batch-status")).to_contain_text("1 invalid row skipped")
    expect(page.locator("table.ledger")).to_contain_text("/100")
    scan("Completed batch")
    capture("batch-results.png")
    page.locator("#decision").select_option("yes")
    page.locator("#kind").select_option("Vessel")
    page.locator("#band").select_option("90-100")
    page.locator("#topic").select_option("sanction")
    page.get_by_role("button", name="Apply filters").click()
    expect(page.locator("table.ledger tbody tr")).to_have_count(1)
    expect(page.get_by_text("Cobalt Meridian", exact=True)).to_be_visible()
    with page.expect_download() as download:
        page.get_by_role("link", name="Export filtered Excel").click()
    assert download.value.suggested_filename == "screening-results.xlsx"
    page.get_by_role("link", name="Inspect row 2").click()
    expect(page.get_by_text("Batch row 2", exact=False)).to_be_visible()
    page.get_by_role("link", name="Threshold policies", exact=True).click()
    page.locator("#policy-appetite").select_option("strict")
    expect(page.locator("#policy-Person")).to_have_value("76")
    page.locator("#policy-Person").fill("77")
    page.locator("#reason").fill("Training review of individual referrals")
    page.get_by_role("button", name="Create policy version").click()
    expect(page.get_by_text("strict-2 (active)", exact=True)).to_be_visible()
    scan("Policy history and administrator form")
    capture("threshold-policies.png")
    page.set_viewport_size({"width": 320, "height": 756})
    page.get_by_role("button", name="Dark mode").click()
    scan("Policy history, mobile dark")
    page.get_by_role("link", name="Batch screening", exact=True).click()
    page.get_by_role("link", name="training-customers.xlsx").click()
    scan("Completed batch, mobile dark")
    frames[0].save(
        MEDIA / "batch-demo.gif",
        save_all=True,
        append_images=frames[1:],
        duration=[1400, 1500, 2000, 2400, 1500],
        loop=0,
        optimize=True,
    )
    print(json.dumps(scans, indent=2))
    assert not errors and all(not row["violations"] for row in scans), errors
    context.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--axe", type=Path, help="Optional local axe.min.js for A/AA scans"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        token = secrets.token_urlsafe(32)
        from screener.storage import Store
        from screener.review.accounts import add_user
        store=Store(tmp)
        store.initialize()
        with store.connect(write=True) as db:
            add_user(db,"Capture fixture","demo.admin","Admin",token)
        env={**os.environ,"SCREENING_HOME":tmp}
        url = f"http://127.0.0.1:{port}"
        with subprocess.Popen(
            [sys.executable, "-m", "screener.cli", "serve", "--port", str(port)],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ) as server:
            try:
                for _ in range(100):
                    try:
                        with urlopen(url + "/health", timeout=1) as response:
                            if response.status == 200:
                                break
                    except OSError:
                        time.sleep(0.1)
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(
                        executable_path=os.getenv("CHROMIUM_PATH")
                    )
                    run(
                        browser,
                        url,
                        token,
                        args.axe.read_text(encoding="utf-8") if args.axe else None,
                    )
                    browser.close()
            finally:
                server.terminate()
                server.wait(timeout=15)


if __name__ == "__main__":
    main()
