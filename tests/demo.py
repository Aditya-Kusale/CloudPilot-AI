"""Check the browser-only dashboard after building or publishing it."""

import os
import sys

from playwright.sync_api import expect, sync_playwright

with sync_playwright() as driver:
    browser = driver.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    url = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/").split("#")[0]
    page.goto(url + "#logs")
    expect(page.locator("#logs")).to_be_visible(timeout=3000)
    page.goto(url)
    expect(page.locator("#sessions")).to_be_visible()
    page.locator("#show-accounts").click()
    expect(page.locator("#accounts")).to_be_visible()
    expect(page).to_have_url(url + "#accounts")
    expect(page.locator(".account button")).to_have_count(0)
    assert page.locator(".portal").evaluate_all(
        "(links) => links.map(a => a.hostname)"
    ) == ["console.aws.amazon.com", "portal.azure.com", "console.cloud.google.com"]
    page.locator('[data-tab="sessions"]').click()
    expect(page).to_have_url(url + "#sessions")
    page.reload()
    expect(page.locator("#sessions")).to_be_visible()
    page.locator("#settings").click()
    page.locator("#minutes").select_option("5")
    page.go_back()
    expect(page.locator("#accounts")).to_be_visible()
    expect(page.locator("dialog")).to_be_hidden()
    expect(page.locator('[data-tab="accounts"]')).to_be_focused()
    expect(page.locator("#timeout")).to_have_text("15 min")
    expect(page.locator('[data-tab="accounts"]')).to_have_attribute("aria-current", "page")
    page.go_forward()
    expect(page.locator("#sessions")).to_be_visible()
    expect(page.locator("#history")).to_contain_text("No sessions yet")
    page.set_viewport_size({"width": 320, "height": 800})
    page.locator("#aws button").press("Enter")
    expect(page.locator("#aws .tint")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#aws .tint")).to_be_focused()
    for provider, name in (("azure", "Azure"), ("gcp", "Google Cloud")):
        page.select_option("#filter", provider)
        expect(page.locator("#history")).to_contain_text(f"No recent {name} sessions", timeout=1500)
        expect(page.locator("#export")).to_be_disabled()
    page.get_by_role("button", name="Show all providers").press("Enter")
    expect(page.locator("#filter")).to_be_focused()
    expect(page.locator("#filter")).to_have_value("")
    expect(page.locator("#history tbody tr")).to_have_count(1)
    history = page.get_by_role("table", name="Session history")
    expect(history.get_by_role("columnheader")).to_have_text([
        "Provider", "Status", "Started (UTC)", "Last activity (UTC)", "Ended (UTC)", "Reason"
    ])
    cells = history.get_by_role("cell")
    expect(cells).to_have_count(6)
    assert "Started (UTC)" in cells.nth(2).evaluate("cell => getComputedStyle(cell, '::before').content")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(page.locator("#export")).to_be_enabled()
    page.set_viewport_size({"width": 1280, "height": 720})
    page.locator("#azure button").click()
    expect(page.locator("#count")).to_have_text("2 / 3")
    page.locator("#aws .end").press("Enter")
    expect(page.locator("#aws .primary")).to_be_focused()
    page.locator("#end-all").press("Enter")
    page.keyboard.press("Escape")
    expect(page.locator("#end-all")).to_be_focused()
    page.keyboard.press("Enter")
    page.locator("#confirm").press("Enter")
    expect(page.locator("#aws .primary")).to_be_focused()
    expect(page.locator("#count")).to_have_text("0 / 3")
    page.locator("[data-tab=logs]").click()
    expect(page).to_have_url(url + "#logs")
    page.fill("#search", "req-demo-001")
    page.go_back()
    expect(page.locator("#sessions")).to_be_visible()
    page.go_forward()
    expect(page.locator("#search")).to_have_value("req-demo-001")
    expect(page.locator("#matches")).to_have_text("3")
    # Force a slower first selection to finish after the second one.
    page.evaluate("""async () => {
        const choose = file => document.querySelector('#file').onchange({target:{files:[file]}});
        let finish;
        const slow = new File(['ERROR stale event'], 'slow.log');
        slow.arrayBuffer = () => new Promise(resolve => { finish = resolve; });
        const pending = choose(slow);
        await choose(new File(['event,source,level,message\\n101,api,ERROR,busy\\n102,web,INFO,ready'], 'latest.csv'));
        finish(new TextEncoder().encode('ERROR stale event').buffer);
        await pending;
    }""")
    expect(page.locator("#filename")).to_have_text("latest.csv")
    page.select_option("#source-filter", "api")
    expect(page.locator("#matches")).to_have_text("1")
    expect(page.locator("#events")).to_contain_text("busy")
    page.set_input_files("#file", {
        "name": "broken.csv", "mimeType": "text/csv",
        "buffer": b'message\n"failure"tail',
    })
    expect(page.locator("#file-error")).to_contain_text("quoted")
    expect(page.locator("#filename")).to_have_text("latest.csv")
    expect(page.locator("#source-filter")).to_have_value("api")
    expect(page.locator("#matches")).to_have_text("1")
    page.set_input_files("#file", {
        "name": "duplicate.csv", "mimeType": "text/csv",
        "buffer": b"Message,message\nfirst,second",
    })
    expect(page.locator("#file-error")).to_contain_text("Duplicate CSV column")
    expect(page.locator("#source-filter")).to_have_value("api")
    expect(page.locator("#events")).to_contain_text("busy")
    page.set_input_files("#file", {
        "name": "mixed.csv", "mimeType": "text/csv",
        "buffer": b"source,level,message\n api ,INFO,online\napi,INFO,ready\n,ERROR,broken\n   ,WARN,slow",
    })
    expect(page.locator("#filename")).to_have_text("mixed.csv")
    expect(page.locator("#source-total")).to_have_text("1 source", timeout=1500)
    for width in (1440, 320):
        page.set_viewport_size({"width": width, "height": 900})
        page.select_option("#source-filter", label="Missing source")
        expect(page.locator("#matches")).to_have_text("2")
        page.select_option("#severity", "Error")
        expect(page.locator("#matches")).to_have_text("1")
        expect(page.locator("#events")).to_contain_text("broken")
        page.locator("#clear-logs").press("Enter")
        expect(page.locator("#matches")).to_have_text("4")
        page.select_option("#source-filter", "api")
        expect(page.locator("#matches")).to_have_text("2")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click("#sample")
    expect(page.locator("#search")).to_be_focused()
    expect(page.locator("#file-error")).to_be_hidden()
    expect(page.locator("#matches")).to_have_text("6")
    page.set_input_files("#file", {
        "name": "regions.log", "mimeType": "text/plain",
        "buffer": b'ERROR service="orders east" retry\nWARN service="orders west" slow\nINFO source="" online',
    })
    expect(page.locator("#source-total")).to_have_text("2 sources")
    for width in (1440, 320):
        page.set_viewport_size({"width": width, "height": 900})
        for label, message in [("orders east", "retry"), ("orders west", "slow"), ("Missing source", "online")]:
            page.select_option("#source-filter", label=label)
            expect(page.locator("#matches")).to_have_text("1")
            expect(page.locator("#events")).to_contain_text(message)
    page.set_input_files("#file", {
        "name": "pages.log", "mimeType": "text/plain",
        "buffer": b"".join(f"INFO event {n}\n".encode() for n in range(1, 102)),
    })
    expect(page.locator("#matches")).to_have_text("101")
    for width in (1440, 390, 320):
        page.set_viewport_size({"width": width, "height": 900})
        for button, number in [("#next", 2), ("#next", 3), ("#previous", 2), ("#previous", 1)]:
            pager = page.locator(button)
            pager.scroll_into_view_if_needed()
            pager.press("Enter")
            results = page.locator("#events")
            expect(results).to_be_focused()
            expect(results).to_have_accessible_name(f"Events Page {number} of 3")
            first = results.locator(".event").first
            expect(first).to_contain_text(f"event {1 + 50 * (number - 1)}")
            expect(first).to_be_in_viewport(ratio=1)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    browser.close()
