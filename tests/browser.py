"""Run with python tests/browser.py. Only touches a disposable session database."""

import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


@contextmanager
def serve(module, args, check_path, **settings):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    cmd = [sys.executable, "-m", module, *args, str(port)]
    with subprocess.Popen(cmd, env={**os.environ, **settings}) as proc:
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    raise RuntimeError(f"{module} exited during startup")
                try:
                    with urlopen(url + check_path, timeout=1):
                        break
                except OSError:
                    time.sleep(0.2)
            else:
                raise TimeoutError(f"{module} failed to start")
            yield url
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def check_retry(page):
    loc = page.locator
    loc('[data-tab="sessions"]').click()
    loc("#filter").focus()
    console = loc("#console")
    console.evaluate("""root => {
        root.retries = 0;
        root.dashboard.update({snapshot: null}, () => root.retries++);
    }""")
    expect(loc("#retry")).to_be_focused(timeout=1500)
    page.keyboard.press("Enter")
    expect(loc("#retry")).to_be_focused(timeout=1500)
    page.keyboard.press("Enter")
    assert console.evaluate("root => root.retries") == 1
    console.evaluate("""root => root.dashboard.update({snapshot: {
        active_sessions: 0, history: [], idle_timeout_minutes: 15, warning_minutes: 2,
        allowed_timeouts: [15, 30],
        providers: ['aws', 'azure', 'gcp'].map(provider => ({provider, session: null}))
    }}, () => {})""")
    expect(loc("#aws .primary")).to_be_focused(timeout=1500)

    loc("#settings").click()
    expect(loc("dialog")).to_be_visible()
    console.evaluate("root => root.dashboard.update({snapshot: null}, () => {})")
    expect(loc("dialog")).to_be_hidden()
    expect(loc("#retry")).to_be_focused(timeout=1500)
    assert loc("dialog").evaluate("dialog => dialog.returnValue") == "cancel"


def check_console(url):
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = b.new_page(viewport={"width": 1440, "height": 945})
        errors = []
        page.on("pageerror", lambda e: errors.append(e))
        page.goto(url)
        page.set_default_timeout(20000)
        expect.set_options(timeout=20000)
        loc = page.locator
        expect(loc("#count")).to_have_text("0 / 3")
        loc("#aws .primary").press("Enter")
        expect(loc("#aws .tint")).to_be_focused()
        expect(loc("#count")).to_have_text("1 / 3")
        wait = loc("#aws .timer").text_content()
        expect(loc("#aws .timer")).not_to_have_text(wait)
        loc("#azure .primary").click()
        expect(loc("#count")).to_have_text("2 / 3")
        loc("#aws .tint").click()
        expect(loc("#notice")).to_contain_text("extended")
        loc("#filter").select_option("gcp")
        expect(loc("#history")).to_contain_text("No recent Google Cloud sessions")
        expect(loc("#export")).to_be_disabled()
        loc("#history button").press("Enter")
        expect(loc("#filter")).to_be_focused()
        expect(loc("#history tbody tr")).to_have_count(2)
        loc("#filter").select_option("aws")
        assert loc("tbody tr").count() >= 1
        with page.expect_download() as download:
            loc("#export").click()
        csv = Path(download.value.path()).read_text()
        assert (
            "Amazon Web Services" in csv and "Azure" not in csv and "Google" not in csv
        )
        loc("#settings").click()
        loc("#minutes").select_option(value="5")
        loc("#confirm").click()
        expect(loc("#timeout")).to_have_text("5 min")
        expect(loc("#settings")).to_be_focused()
        expect(loc("#filter")).to_have_value("aws")
        loc("#filter").select_option("")
        loc("#aws .end").press("Enter")
        expect(loc("#aws .primary")).to_be_focused()
        expect(loc("#count")).to_have_text("1 / 3")
        loc("#gcp .primary").click()
        expect(loc("#count")).to_have_text("2 / 3")
        page.set_viewport_size({"width": 390, "height": 844})
        loc("#end-all").click()
        page.get_by_text("Cancel").click()
        expect(loc("#count")).to_have_text("2 / 3")
        loc("#end-all").press("Enter")
        loc("#confirm").press("Enter")
        expect(loc("#aws .primary")).to_be_focused()
        expect(loc("#count")).to_have_text("0 / 3")
        loc("#settings").click()
        loc("#minutes").select_option(value="15")
        loc("#confirm").click()
        expect(loc("#timeout")).to_have_text("15 min")
        loc('[data-tab="logs"]').click()
        page.set_viewport_size({"width": 1440, "height": 945})
        expect(loc("#matches")).to_have_text("6")
        loc('#levels [data-level="Warning"]').click()
        expect(loc("#matches")).to_have_text("1")
        expect(loc("#severity")).to_have_value("Warning")
        loc("#severity").select_option("Error")
        expect(loc('#levels [data-level="Error"]')).to_have_attribute("aria-pressed", "true")
        expect(loc("#matches")).to_have_text("2")
        loc("#search").fill("pool")
        expect(loc("#matches")).to_have_text("0")
        loc("#file").set_input_files(
            {
                "name": "hello.csv",
                "mimeType": "text/csv",
                "buffer": b'message,level,source\r\n"hi, <script>test",ERROR,feedback\r\n"status good",INFO,api\r\n',
            }
        )
        expect(loc("#matches")).to_have_text("2")
        expect(loc(".message").first).to_have_text("hi, <script>test")
        loc("#source-filter").select_option("feedback")
        expect(loc("#matches")).to_have_text("1")
        loc("#clear-logs").click()
        expect(loc("#matches")).to_have_text("2")
        loc("#search").fill("status")
        expect(loc("#matches")).to_have_text("1")
        print("waiting 16s to test component", flush=True)
        page.wait_for_timeout(16000)
        expect(loc("#matches")).to_have_text("1")
        expect(loc("#search")).to_have_value("status")
        loc("#file").set_input_files(
            {"name": "hello.csv", "mimeType": "text/csv", "buffer": b"bad field\n13\n"}
        )
        expect(loc("#file-error")).to_be_visible()
        loc("#sample").click()
        expect(loc("#matches")).to_have_text("6")
        loc("#file").set_input_files(
            {
                "name": "hello.log",
                "mimeType": "text/plain",
                "buffer": b"WARN id=12\n" * 60,
            }
        )
        expect(loc("#matches")).to_have_text("60")
        loc("#next").click()
        expect(loc("#events")).to_be_focused()
        assert loc(".event").count() == 10
        loc("#previous").click()
        expect(loc("#events")).to_be_focused()
        assert loc(".event").count() == 50
        loc('[data-tab="sessions"]').click()
        for view in ("sessions", "accounts", "logs"):
            loc(f'[data-tab="{view}"]').click()
            for w in [
                320,
                360,
                375,
                390,
                430,
                480,
                550,
                680,
                721,
                768,
                860,
                1024,
                1200,
                1440,
            ]:
                page.set_viewport_size({"width": w, "height": 910})
                overflow = loc("#console").evaluate(
                    "(el)=>el.scrollWidth-el.clientWidth"
                )
                assert overflow <= 1, (view, w, overflow)
        check_retry(page)
        print("Errors:", errors, flush=True)
        assert not errors
        b.close()


if __name__ == "__main__":
    with (
        TemporaryDirectory() as directory,
        serve(
            "uvicorn",
            ["backend.main:app", "--port"],
            "/api/v1/health",
            DATABASE_URL="sqlite:///" + (Path(directory) / "test.db").as_posix(),
        ) as api,
        serve(
            "streamlit",
            [
                "run",
                "frontend/app.py",
                "--server.headless=true",
                "--server.address=127.0.0.1",
                "--server.port",
            ],
            "/_stcore/health",
            FRONTEND_API_URL=api,
            STREAMLIT_BROWSER_GATHER_USAGE_STATS="false",
        ) as ui,
    ):
        check_console(ui)
