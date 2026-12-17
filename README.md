# CloudPilot AI

**[Open dashboard](https://cloudpilot-aditya.vercel.app/)** · [Run the API version locally](#run-locally)

The public dashboard runs in one browser tab. Start a session, extend the timer, end it and export its history. Reloading resets the simulation. The log explorer processes files locally.

To reproduce the hosted version, run `python build_demo.py` and serve `dist/` with `python -m http.server 8000 --directory dist --bind 127.0.0.1`.

Run independent local sessions for AWS, Microsoft Azure and Google Cloud. Inspect application logs from a second tab in the same dashboard.

**Local simulation only.** The browser displays the state of a local FastAPI service. It never signs in to a provider or changes any cloud resources. Provider authentication, live metrics, billing, tenant accounts and AI analysis are future work. No cloud credentials or AI keys are required.

![The session center showing AWS and Google Cloud simulations running alongside an inactive Azure session](docs/session-center.png)

<details>
<summary>Log explorer with severity filters and sample events</summary>

![Log explorer with severity filters and sample events](docs/log-explorer.png)

</details>

## Try the dashboard

1. In **Sessions**, start AWS and Azure. The countdowns are independent. **Extend** records activity for one provider. **End** leaves other sessions running. **End all sessions** asks for confirmation.
2. Open the gear to select a 5, 10, 15 or 30 minute idle timeout. The API recalculates deadlines from the last activity, so a shorter setting can immediately end a session. A warning appears during the final two minutes by default.
3. Filter the latest 25 sessions by provider and download the visible history as CSV. Start, last activity and end times are in UTC.
4. Open **Log explorer** to inspect the bundled orders-service sample. Select **Error** under **Severity breakdown** and search for `req-demo-001` to trace two failures. Clear the filter to see the successful retry. Select the same level again to deselect it. Multi-source files also support filtering by source.

### Local files

Choose a UTF-8 LOG, TXT or CSV file of up to 2 MB and 10,000 events. The log explorer reads files in browser memory, even when the session API is offline. Loading the sample or reloading the page discards the current file.

- Text logs use one event per line. The parser recognizes optional leading ISO timestamps, common severity names and `service=` or `source=` fields. Unrecognized levels appear under **Other**.
- CSV files require a header with a `message` column. Optionally include `timestamp`, `level` and `source`. Quoted fields can contain commas and line breaks.
- The explorer shows up to five recurring errors and warnings, grouped by level, source and message after ignoring `request_id` and `trace_id` values. This is deterministic parsing without AI inference.

## Run locally

Use Python 3.11 or newer. From the repository root, create a virtual environment.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows PowerShell, activate with `.\.venv\Scripts\Activate.ps1`.

Start the API in one terminal.

```bash
python -m uvicorn backend.main:app --reload
```

Check [API health](http://127.0.0.1:8000/api/v1/health) or [API docs](http://127.0.0.1:8000/docs). In a second terminal with the same environment activated, start Streamlit.

```bash
python -m streamlit run frontend/app.py --server.address 127.0.0.1
```

Open [the dashboard](http://127.0.0.1:8501). The frontend defaults to `http://127.0.0.1:8000`. To use another API port, set `FRONTEND_API_URL` in the frontend environment or copy `.env.example` to `.env` and edit that value. To move the SQLite file, set `DATABASE_URL` in `.env` or in the API process environment before starting it, for example `sqlite:///./data/cloudpilot.db`.

## Tests

With Playwright installed and the static site running, use `python tests/demo.py http://127.0.0.1:8000/` to check the browser demo.

```bash
python -m pytest -q
ruff check backend frontend tests
```

The Python tests use isolated SQLite databases. Run the optional browser log parser tests with Node.js 18 or newer, without installing any npm packages.

```bash
node --test tests/logs.test.mjs
```

### Optional browser checks

The browser suite starts its own API and Streamlit processes on loopback ports with a temporary SQLite database. It checks session controls, timeouts, exports, log filtering, file errors and narrow layouts.

```sh
python -m pip install playwright
python -m playwright install chromium
python tests/browser.py
```

Set `CHROMIUM_PATH` to use an installed Chromium instead of downloading one.

## Security and scope

Keep this prototype on a trusted local machine. All clients of one API share a single SQLite database and can change the same sessions and settings. There is no user authentication or tenant isolation. Use sanitized logs and never commit credentials, private keys, databases or `.env` files.

See the [architecture](ARCHITECTURE.md) for the current boundaries and the [roadmap](PROJECT_ROADMAP.md) for planned cloud and DevOps features.

## Author

**Aditya Kusale** · [GitHub](https://github.com/Aditya-Kusale) · [LinkedIn](https://www.linkedin.com/in/aditya-kusale/)
