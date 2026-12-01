"""Record genuine localhost trade and automatic refresh flows using fictional data."""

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
from playwright.sync_api import sync_playwright

from screener.datasets import SEED
from screener.providers.local import LocalProvider, build
from screener.review.accounts import add_user
from screener.storage import Store
from screener.trade import add_rule

MEDIA = Path(__file__).resolve().parents[1] / "docs/media"


def capture(browser, url, store, password):
    page = browser.new_page(viewport={"width": 1280, "height": 920}, bypass_csp=True)
    page.goto(url + "/login")
    page.get_by_label("Username").fill("trade.analyst")
    page.get_by_label("Password").fill(password)
    page.get_by_role("button", name="Sign in", exact=True).click()
    frames = []

    def shot(name):
        path = MEDIA / (name + ".png")
        page.screenshot(path=path, animations="disabled")
        with Image.open(path) as img:
            frames.append(
                img.convert("RGB").resize((960, 690), Image.Resampling.LANCZOS)
            )
        if os.getenv("AXE_PATH"):
            page.evaluate(Path(os.environ["AXE_PATH"]).read_text())
            bad = page.evaluate(
                """async()=> (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa','wcag22aa']}})).violations.map(v=>[v.id,v.nodes.map(n=>n.target)])"""
            )
            assert not bad, (name, bad)

    def gif(name):
        frames[0].save(
            MEDIA / (name + ".gif"),
            save_all=True,
            append_images=frames[1:],
            duration=2300,
            loop=0,
        )
        frames.clear()

    # Exercise a failed external selection without making any external request.
    page.locator("#kind-vessel").check()
    page.get_by_label("Name", exact=True).fill("Northglass Dawn")
    page.get_by_label("Dow Jones Risk").check()
    page.get_by_label("OpenSanctions / yente").check()
    page.get_by_role("button", name="Screen name", exact=True).click()
    assert "2 of 3 providers completed" in page.locator("main").inner_text()
    assert "9876543" in page.locator("main").inner_text()
    shot("provider-partial")
    frames.clear()
    page.get_by_role("link", name="Trade screening", exact=True).click()
    page.get_by_label("Transaction reference").fill("LC-TRAIN-014")
    for field, value in {
        "buyer": "Sable Quay Logistics",
        "seller": "Pebbleton Exporters",
        "issuing_bank": "Thimble Bank",
        "advising_bank": "Slate Bank",
        "imo": "9876543",
        "loading": "Marble Landing",
        "discharge": "Twine Harbour",
        "loading_country": "ca",
        "goods": "Palletised ceramic tiles",
    }.items():
        page.locator("#" + field).fill(value)
    page.evaluate("scrollTo(0,0)")
    shot("trade-form")
    page.get_by_role("button", name="Screen transaction").click()
    body = page.locator("main").inner_text()
    assert "Training route review" in body and "Palletised ceramic tiles" in body
    shot("trade-outcomes")
    page.get_by_role("link", name="Vessel", exact=True).click()
    page.get_by_role("link", name="Open · Alert", exact=False).click()
    assert "LC-TRAIN-014" in page.locator("main").inner_text()
    shot("trade-party-alert")
    gif("trade-demo")
    page.get_by_role("link", name="Monitoring", exact=True).click()
    for ref, name in [
        ("MON-01", "Muhammad Ould Al-Nouri"),
        ("MON-02", "Petra Veldrun"),
    ]:
        for label, value in [
            ("List name", "Trade customers"),
            ("Customer reference", ref),
            ("Submitted name", name),
        ]:
            page.get_by_label(label, exact=True).fill(value)
        page.get_by_role("button", name="Save customer").click()

    def await_pass(expected):
        end = time.monotonic() + 65
        while time.monotonic() < end:
            with store.connect() as db:
                events = db.execute(
                    "SELECT count(*) FROM audit WHERE action='monitoring.screened'"
                ).fetchone()[0]
                if events >= expected:
                    return db.execute(
                        "SELECT count(*) FROM alerts WHERE customer LIKE 'MON-%'"
                    ).fetchone()[0]
            time.sleep(0.25)
        raise RuntimeError("Scheduled worker did not process the release.")

    assert await_pass(2) == 1
    page.reload()
    shot("monitoring-baseline")
    local = LocalProvider(store.directory)
    source = store.directory / "training.jsonl"
    source.write_bytes(
        SEED.read_bytes().rstrip()
        + b"\n"
        + json.dumps(
            {
                "schema": "Person",
                "id": "NEW-01",
                "properties": {"name": ["Petra Veldrun"]},
            }
        ).encode()
    )

    def publish(version):
        with local.lock:
            build(local.path, source, "json", {**local.snapshot(), "version": version})

    publish("fixture-refresh-2")
    assert await_pass(4) == 2
    page.reload()
    row = page.locator("tr").filter(has_text="MON-02")
    row.get_by_role("link").click()
    assert "fixture-refresh-2" in page.locator("main").inner_text()
    shot("monitoring-new-hit")
    page.get_by_role("link", name="Open · Alert", exact=False).click()
    shot("monitoring-alert")
    gif("monitoring-demo")
    publish("fixture-refresh-3")
    assert await_pass(6) == 2
    print(
        "Trade: 7 parties, 2 referrals, 1 fictional route flag. Monitoring: 1 baseline, 1 new, 0 duplicates on second refresh."
    )


def main():
    with tempfile.TemporaryDirectory() as directory:
        store = Store(directory)
        store.initialize()
        password = secrets.token_urlsafe(24)
        with store.connect(write=True) as db:
            add_user(db, "Fixture", "trade.analyst", "Analyst", password)
            add_rule(
                db,
                "Fixture",
                "Sanctions programme",
                "ca",
                "Training route review",
                "Fictional training rule, 2026-12-01",
            )
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        env = {
            **os.environ,
            "SCREENING_HOME": directory,
            "FOLIO_YENTE_URL": "",
            "FOLIO_DJ_MODE": "mock",
        }
        server = subprocess.Popen(
            [sys.executable, "-m", "screener.cli", "serve", "--port", str(port)],
            env=env,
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
                capture(browser, url, store, password)
                browser.close()
        finally:
            server.terminate()
            server.wait(timeout=20)


if __name__ == "__main__":
    main()
