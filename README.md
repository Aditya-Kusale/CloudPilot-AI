# CloudPilot AI

**[Cloud sign-in](https://cloudpilot-aditya.vercel.app/#accounts)** · [Session simulator](https://cloudpilot-aditya.vercel.app/) · [Run the API locally](#run-locally)

Open AWS, Microsoft Azure or Google Cloud from **Accounts**. Each provider handles sign-in on its own website. The public dashboard cannot verify who signed in. Use the private launcher below to check an account from CloudPilot.

![Cloud accounts with links to the three official consoles](docs/cloud-accounts.png)

## Cloud sign-in

**Read resource status** checks your identity again and groups resources by state. It uses the AWS profile region (EC2 and CloudWatch metric alarms), current Azure subscription (VMs), or Google Cloud project (Compute Engine). Set the environment variable `CLOUDPILOT_GCP_PROJECT` to your project ID before launching for Google Cloud. This optional action requires read permissions and can make metered API calls. Missing permissions and timeouts show as unavailable. No resources are modified.

Use a trusted computer with Python 3.11 or newer and a desktop browser. Install only the CLI for the provider you want to use. Choose a low-privilege test identity. CloudPilot reads identity and optional resource counts, but the CLI login may grant wider permissions.

| Provider | Setup | What the private dashboard checks |
| --- | --- | --- |
| AWS | Install [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html). Run `aws configure sso --profile cloudpilot` once using your organization's IAM Identity Center start URL, SSO region and assigned role. | Runs SSO login for that profile and displays the account number returned by STS GetCallerIdentity. |
| Azure | Install the [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli). | Checks that the CLI can obtain an access token and displays the active account name. |
| Google Cloud | Install the [Google Cloud CLI](https://cloud.google.com/sdk/docs/install). | Checks token availability and displays the active account email. |

From the repository root, run the following command. No Python dependencies are required for this mode.

```bash
python connect.py
```

The private dashboard checks for each provider’s command-line tool on your computer. **CLI found** means the executable is available. Sign in or check identity to verify the account. If you see **CLI missing**, follow the installation link and restart the launcher. **Open console** remains available without the CLI.

Google Cloud sign-in and identity checks work without a project ID. To enable **Read resource status**, set `CLOUDPILOT_GCP_PROJECT` before launching. The dashboard receives only the setup flags, without local installation paths or the configured project ID.

1. A private dashboard opens on 127.0.0.1. If it doesn't, open the URL printed in your terminal on that computer. Keep the URL private.
2. Choose **Sign in** under the provider. Complete sign-in and any MFA in the provider's browser window. Never paste credentials into CloudPilot. If the browser doesn't open, check your CLI installation and default browser.
3. Return to **Accounts** to see the verified identity and timestamp. **Check identity** runs the check again without starting login. A timestamp records a past check and does not guarantee continued access.
4. Close the tab and press Ctrl+C in the terminal to stop the launcher. Azure and Google CLI configurations are temporary. Removing local files does not revoke provider grants or end browser sessions. AWS uses your existing SSO cache. To clear **all** cached AWS CLI SSO sessions, use `aws sso logout` only if you intend to sign out of every SSO profile. Sign out of the provider consoles separately.

**Sessions are simulated.** Timers and End all affect only the simulator. They do not control cloud credentials, billable resources or console logins. The public version stores sessions in memory until reload. The optional Streamlit and FastAPI version uses SQLite. Both process logs in the browser.

Build the public version with `python build_demo.py` and serve it with `python -m http.server 8000 --directory dist --bind 127.0.0.1`. Never expose the private launcher through a tunnel or shared server.

![The session center showing AWS and Google Cloud simulations running alongside an inactive Azure session](docs/session-center.png)

<details>
<summary>Log explorer with severity filters and sample events</summary>

![Log explorer with severity filters and sample events](docs/log-explorer.png)

</details>

## Try the dashboard

1. In **Sessions**, start AWS and Azure. The countdowns are independent. **Extend** records activity for one provider. **End** leaves other sessions running. In the browser demo, switching tabs with Back or Forward cancels pending settings and end-all confirmations. **End all sessions** asks for confirmation and returns keyboard focus to the first **Start session** button when all sessions end. Keyboard focus moves to **Extend** after starting a session and back to **Start session** after ending it.
2. Open the gear to select a 5, 10, 15 or 30 minute idle timeout. The API recalculates deadlines from the last activity, so a shorter setting can immediately end a session. A warning appears during the final two minutes by default.
3. Filter the latest 25 sessions by provider and download the visible history as CSV. If the filter finds no sessions, choose **Show all providers** to see the full list again. Start, last activity and end times are in UTC. On small screens, history appears as cards with table headers available to screen readers.
4. Open **Log explorer** to inspect the bundled orders-service sample. Select **Error** under **Severity breakdown** and search for `req-demo-001` to trace two failures. Clear the filter to see the successful retry. Select the same level again to deselect it. The source filter ignores surrounding spaces. When a file includes both named and unlabeled events, choose **Missing source** to isolate the unlabeled events.

If the session API goes offline, CloudPilot cancels any open session dialog and moves focus from unavailable controls to **Retry**. **Retry** keeps focus while the request is pending. When the API recovers, focus moves to the first provider action if you are still on **Retry**.

### Local files

Choose a UTF-8 LOG, TXT or CSV file of up to 2 MB and 10,000 events. The log explorer reads files in browser memory, even when the session API is offline. Loading the sample or reloading the page discards the current file.

- Each page shows up to 50 matching events. **Next** and **Previous** move focus to the new page and bring its first event into view. **Load sample** returns focus to search.
- Text logs use one event per line. The parser recognizes optional leading ISO timestamps, common severity names and `service=` or `source=` fields. Quote multiword source names, for example `service="orders east"` or `source='orders west'`. The filter uses the full name and the event message keeps the quotes. Unrecognized levels appear under **Other**.
- CSV files require a header with a `message` column. Optionally include `timestamp`, `level` and `source`. These names take priority over aliases such as `event` and `service`, regardless of column order. If the selected header occurs twice, rename one copy before importing. Quoted fields can contain commas and line breaks. Double any quote inside a quoted field.
- The latest file selection takes priority, even if an earlier file is still loading. If validation fails, the current log and filters stay in place.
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

### Dashboard navigation

The standalone demo and private launcher support `#sessions`, `#accounts` and `#logs`. Back and Forward switch views without clearing the current log or filters. Reloading clears browser-only data. Keep private launcher URLs on your own device.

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
python -m tests.accounts
```

The private Accounts browser test uses mocked AWS, Azure and Google Cloud responses. It checks keyboard focus, identity verification, resource status and error recovery without contacting providers.

Set `CHROMIUM_PATH` to use an installed Chromium instead of downloading one.

## Security and scope

Keep this prototype on a trusted local machine. All clients of one API share a single SQLite database and can change the same sessions and settings. There is no user authentication or tenant isolation. Use sanitized logs and never commit credentials, private keys, databases or `.env` files.

See the [architecture](ARCHITECTURE.md) for the current boundaries and the [roadmap](PROJECT_ROADMAP.md) for planned cloud and DevOps features.

## Author

**Aditya Kusale** · [GitHub](https://github.com/Aditya-Kusale) · [LinkedIn](https://www.linkedin.com/in/aditya-kusale/)
