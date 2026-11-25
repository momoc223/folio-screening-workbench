"""Capture the README from the running, synthetic-only application."""

import argparse
import io
import os
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    output = ROOT / "docs" / "media"
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(
            viewport={"width": 1280, "height": 850},
            color_scheme="light",
            reduced_motion="reduce",
        )
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(args.url)
        assert page.request.get(args.url + "/api/v1/dataset").json()["demo"], (
            "Use fictional fixtures only"
        )
        page.get_by_role("heading", name="Single screening", exact=True).wait_for()
        frames = []

        def frame():
            frames.append(
                Image.open(io.BytesIO(page.screenshot()))
                .convert("RGB")
                .resize((960, 638), Image.Resampling.LANCZOS)
            )

        frame()
        page.screenshot(path=output / "screening-desk.png")
        page.get_by_role("button", name="Name variant Mohamed Ould El Nouri").click()
        page.locator("#name").fill("Mohamed Ould El Neri")
        page.locator("[name=country]").fill("MR")
        frame()
        page.get_by_role("button", name="Run screening").click()
        page.get_by_role("heading", name="1 potential match").wait_for()
        frame()
        page.get_by_text("Match explanation", exact=True).click()
        page.locator("#results").evaluate("e => e.scrollIntoView({block:'start'})")
        frame()
        page.locator("#results").screenshot(path=output / "match-evidence.png")
        page.get_by_role("link", name="Data coverage", exact=True).click()
        page.get_by_role("heading", name="Data coverage", exact=True).wait_for()
        frame()
        frames[0].save(
            output / "screening-demo.gif",
            save_all=True,
            append_images=frames[1:],
            duration=[1300, 1500, 1500, 2600, 1400],
            loop=0,
            optimize=True,
        )
        page.get_by_role("link", name="Screening desk", exact=True).click()
        page.get_by_role("button", name="Toggle light or dark mode").click()
        assert page.locator("html").get_attribute("data-theme") == "dark"
        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_role("button", name="Former vessel name Northglass Dawn").click()
        page.get_by_role("button", name="Run screening").click()
        assert page.get_by_role("heading", name="Cobalt Meridian").count() == 1
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    main()
