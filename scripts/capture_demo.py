"""Capture the fictional analyst workflow. Install the media extra and Chromium first."""

import argparse
import io
import os
from pathlib import Path

from PIL import Image
from media_session import sign_in
from playwright.sync_api import sync_playwright

MEDIA = Path(__file__).resolve().parents[1] / "docs" / "media"


def capture(page, url):
    sign_in(page,url)
    assert page.request.get(url + "/api/v1/dataset").json()["demo"], (
        "Use the fictional dataset"
    )
    page.goto(url)
    page.get_by_role("heading", name="Screen a name").wait_for()
    frames = []

    def frame(filename=None):
        image = page.screenshot()
        if filename:
            (MEDIA / filename).write_bytes(image)
        with Image.open(io.BytesIO(image)) as shot:
            frames.append(
                shot.convert("RGB").resize((960, 638), Image.Resampling.LANCZOS)
            )

    frame("screening-desk.png")
    page.get_by_label("Name", exact=True).fill("M. Ag Tisrane")
    page.get_by_label("Nationality", exact=True).fill("ML")
    frame()
    page.get_by_role("button", name="Screen name", exact=True).click()
    page.get_by_role("heading", name="1 potential match").wait_for()
    frame("results.png")
    page.locator("summary").first.click()
    page.locator("#results").evaluate("el => el.scrollIntoView()")
    frame()
    page.locator("#results").screenshot(path=MEDIA / "match-evidence.png")
    page.get_by_role("link", name="Data coverage", exact=True).click()
    page.screenshot(path=MEDIA / "coverage.png", full_page=True)
    frame()
    page.get_by_role("link", name="Screen a name", exact=True).click()
    page.get_by_label("Date of birth", exact=True).fill("1980-13")
    page.get_by_role("button", name="Screen name", exact=True).click()
    page.locator("#error-summary").wait_for()
    page.screenshot(path=MEDIA / "validation.png", full_page=True)
    frames[0].save(
        MEDIA / "screening-demo.gif",
        save_all=True,
        append_images=frames[1:],
        duration=[1200, 1400, 1500, 2400, 1500],
        loop=0,
        optimize=True,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    options = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(
            viewport={"width": 1280, "height": 850},
            color_scheme="light",
            reduced_motion="reduce",
            timezone_id="UTC",
        )
        capture(page, options.url.rstrip("/"))
        browser.close()


if __name__ == "__main__":
    main()
