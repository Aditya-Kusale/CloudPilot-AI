"""Exercise the private dashboard with mocked providers and no cloud requests."""

import os
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

import connect


def check(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    expect(page.locator("#accounts")).to_be_visible()
    for index, provider in enumerate(("aws", "azure", "gcp")):
        account = page.locator(".account").nth(index)
        login, check_id, resources = account.locator("button").all()
        status = account.get_by_role("status")
        identity = provider + "-user@example.test"
        with patch("connect.verify") as verify, patch("connect.health") as health:
            verify.return_value = {
                "identity": identity,
                "checked": "2026-01-01T00:00:00+00:00",
            }
            health.return_value = {"Instances": {"running": 2}, "Alerts": None}
            # A second activation during the same request must be ignored.
            login.focus()
            login.evaluate("(button) => { button.click(); button.click(); }")
            expect(status).to_contain_text(identity)
            verify.assert_called_once()
            assert verify.call_args.args[:2] == (provider, True)
            expect(login).to_be_focused(timeout=1500)
            resources.press("Enter")
            report = account.locator(".resource-report")
            expect(report).to_contain_text("running · 2")
            expect(report).to_contain_text("Unavailable")
            assert health.call_args.args[0] == provider
            verify.side_effect = FileNotFoundError()
            check_id.press("Enter")
            expect(status).to_contain_text("Install")
            expect(status).not_to_contain_text(identity)
            expect(report).to_be_empty()
            expect(check_id).to_be_focused(timeout=1500)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    page.close()
    print("Private accounts passed at", width)


if __name__ == "__main__":
    with TemporaryDirectory() as directory, connect.make_server(directory) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as driver:
                browser = driver.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
                for width in (1440, 390, 320):
                    check(browser, "http://" + server.host + server.path + "#accounts", width)
                browser.close()
        finally:
            server.shutdown()
            thread.join()
