"""Exercise key tasks and run local axe-core WCAG A/AA checks on each named state."""

import argparse
import json
import os
from pathlib import Path

from media_session import sign_in
from playwright.sync_api import expect, sync_playwright

TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22a", "wcag22aa"]


def walkthrough(browser, url, axe):
    results = []
    errors = []
    context = browser.new_context(
        viewport={"width": 1280, "height": 850}, color_scheme="light", bypass_csp=True
    )  # Instrumentation only, for injecting axe.
    page = context.new_page()
    page.on("pageerror", lambda err: errors.append(str(err)))
    sign_in(page,url)
    assert page.request.get(url + "/api/v1/dataset").json()["demo"]

    def check(state):
        page.evaluate(axe)
        report = page.evaluate(
            """async tags => {
          const r = await axe.run(document, {runOnly:{type:'tag', values:tags}});
          return { violations: r.violations.map(v => ({ id:v.id, targets:v.nodes.map(n=>n.target) })),
                   incomplete: r.incomplete.map(v=>v.id) };
        }""",
            TAGS,
        )
        results.append({"state": state, **report})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (
            state
        )

    page.goto(url)
    page.keyboard.press("Tab")
    expect(page.get_by_text("Skip to main content")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("main")).to_be_focused()
    check("Search, desktop light")
    page.get_by_label("Name", exact=True).fill("محمد ولد النوري")
    page.get_by_label("Name", exact=True).press("Enter")
    expect(page.get_by_role("heading", name="1 potential match")).to_be_visible()
    check("Arabic result, desktop light")
    page.locator("summary").focus()
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", name="Identity comparison")).to_be_visible()
    check("Expanded evidence, desktop light")
    page.get_by_role("button", name="Edit search details").click()
    expect(page.get_by_label("Name", exact=True)).to_have_value("محمد ولد النوري")
    page.get_by_label("Date of birth", exact=True).fill("2000-13")
    page.get_by_label("Nationality", exact=True).fill("Invalidland")
    page.get_by_label("Date of birth", exact=True).press("Enter")
    expect(page.locator("#error-summary")).to_be_focused()
    check("Two validation errors, desktop light")
    page.locator('#error-summary a[href="#dob"]').focus()
    page.keyboard.press("Enter")
    expect(page.locator("#dob")).to_be_focused()
    page.locator("#dob").fill("1974")
    page.locator("#country").fill("MR")
    page.locator("#country").press("Enter")
    expect(page.locator("tr.match th").first).to_have_text("Muhammad Ould Al-Nouri")
    check("Corrected search with multiple referrals")

    page.get_by_role("link", name="Screen another name").click()
    for sample, expected in [
        ("Mohamed Ould El Nouri", "Muhammad Ould Al-Nouri"),
        ("Sable Quay Logistics", "Sable Quay Logistics SARL"),
        ("Northglass Dawn", "Cobalt Meridian"),
    ]:
        page.get_by_role("button", name=sample, exact=True).click()
        expect(
            page.locator("tr.match th").filter(has_text=expected).first
        ).to_be_visible()
        page.get_by_role("link", name="Screen another name").click()

    page.locator("#name").fill(os.getenv("FOLIO_EMPTY_EXAMPLE", "Unrelated Example"))
    page.locator("#name").press("Enter")
    expect(page.get_by_role("heading", name="0 potential matches")).to_be_visible()
    check("Zero referrals, desktop light")
    page.get_by_role("link", name="Data coverage", exact=True).click()
    expect(page.locator('nav [aria-current="page"]')).to_have_text("Data coverage")
    check("Coverage, desktop light")
    page.get_by_role("button", name="Dark mode").click()
    check("Coverage, desktop dark")
    page.set_viewport_size({"width": 320, "height": 756})
    check("Coverage, 320px dark")
    page.get_by_role("link", name="Screen a name", exact=True).click()
    page.get_by_label("Vessel", exact=True).check()
    expect(page.get_by_label("Date of birth")).to_be_hidden()
    check("Vessel form, 320px dark")
    page.locator("#name").fill("Renamed vessel")
    page.get_by_label("IMO number", exact=True).fill("9876543")
    page.locator("#id_value").press("Enter")
    expect(page.locator("tr.match th").first).to_have_text("Cobalt Meridian")
    check("IMO result, 320px dark")
    page.locator("summary").first.focus()
    page.keyboard.press("Space")
    check("Expanded evidence, 320px dark")
    page.get_by_role("link", name="Screen another name").click()
    page.get_by_role("button", name="Screen name", exact=True).click()
    expect(page.locator("#error-summary")).to_be_focused()
    check("Required name error, 320px dark")

    plain = browser.new_context(java_script_enabled=False)
    nojs = plain.new_page()
    plain.add_cookies(context.cookies())
    nojs.goto(url)
    nojs.get_by_label("Vessel", exact=True).check()
    nojs.locator("#name").fill("Northglass Dawn")
    nojs.locator("#name").press("Enter")
    expect(nojs.locator("tr.match th").first).to_have_text("Cobalt Meridian")
    nojs.locator("summary").first.click()
    expect(nojs.get_by_role("heading", name="Source evidence")).to_be_visible()
    plain.close()
    context.close()
    print(json.dumps(results, indent=2))
    assert not errors, errors
    assert all(not state["violations"] for state in results), "See violations above"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--axe", type=Path, required=True, help="Local path to axe.min.js"
    )
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        walkthrough(browser, args.url.rstrip("/"), args.axe.read_text(encoding="utf-8"))
        browser.close()


if __name__ == "__main__":
    main()
