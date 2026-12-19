"""Build a self-contained dashboard for static hosting."""

import json
from pathlib import Path

base = Path(__file__).resolve().parent


def read(path):
    return (base / path).read_text(encoding="utf-8")


def render(key=None, setup=None):
    sample = json.dumps(read("sample_logs/application_sample.log")).replace(
        "<", r"\u003c"
    )
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CloudPilot AI · Session center</title><link rel="icon" href="data:,">
<style>body {{margin:0}} {read("frontend/styles.css")}</style></head>
<body>{read("frontend/index.html")}
<script type="module">
const localKey = {json.dumps(key)};
const localSetup = {json.dumps(setup if key else None)};
const sample = {sample};
{read("frontend/logs.mjs")}
{read("frontend/console.js")}
{read("frontend/browser.js")}
</script></body></html>"""
    return page


def build():
    page = render()
    output = base / "dist"
    output.mkdir(exist_ok=True)
    (output / "index.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    build()
