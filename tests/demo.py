"""Check the browser-only dashboard after building or publishing it."""

import os
import sys

from playwright.sync_api import expect, sync_playwright

with sync_playwright() as driver:
    browser = driver.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/")
    page.locator("#aws button").click()
    page.locator("#azure button").click()
    expect(page.locator("#count")).to_have_text("2 / 3")
    page.locator("#aws .end").click()
    page.locator("#end-all").click()
    page.locator("#confirm").click()
    expect(page.locator("#count")).to_have_text("0 / 3")
    page.locator("[data-tab=logs]").click()
    page.fill("#search", "req-demo-001")
    expect(page.locator("#matches")).to_have_text("3")
    for width in (1440, 390, 320):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    browser.close()
