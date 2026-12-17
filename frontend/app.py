"""Streamlit host for the local CloudPilot session console."""

from os import getenv
from pathlib import Path

import httpx
import streamlit as st
from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_URL = "http://127.0.0.1:8000"
API_URL = (
    getenv("FRONTEND_API_URL")
    or dotenv_values(ROOT / ".env").get("FRONTEND_API_URL")
    or DEFAULT_URL
).rstrip("/")
PROVIDERS = {"aws": "AWS", "azure": "Azure", "gcp": "Google Cloud"}


def asset(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


st.set_page_config(page_title="CloudPilot AI", page_icon="✈️", layout="wide")
st.html("""
<style>
    [data-testid="stHeader"] { display: none; }
    [data-testid="stMainBlockContainer"] { padding: 0; max-width: none; }
    [data-testid="stAppViewContainer"] { background: #f6f8fc; }
</style>
""")

console = st.components.v2.component(
    "cloudpilot",
    html=asset("index.html"),
    css=asset("styles.css"),
    js=asset("logs.mjs") + "\n" + asset("console.js"),
)


def sessions(method: str = "GET", path: str = "", payload: dict | None = None) -> dict:
    response = httpx.request(
        method, f"{API_URL}/api/v1/sessions{path}", json=payload, timeout=4.0
    )
    response.raise_for_status()
    return response.json()


def perform_action(action: dict) -> str:
    verb = action.get("verb")
    if verb == "settings":
        minutes = action.get("minutes")
        if minutes not in (5, 10, 15, 30):
            raise ValueError("Unsupported timeout.")
        sessions("POST", "/settings", {"idle_timeout_minutes": minutes})
        return f"Idle timeout updated to {minutes} minutes."
    if verb == "end-all":
        sessions("POST", "/end-all")
        return "All sessions ended."
    provider = action.get("provider")
    labels = {"start": "started", "end": "ended", "activity": "extended"}
    if verb not in labels or provider not in PROVIDERS:
        raise ValueError("Unknown session action.")
    sessions("POST", f"/{provider}/{verb}")
    return f"{PROVIDERS[provider]} session {labels[verb]}."


def handle_action() -> None:
    """Only relay explicit, allowlisted actions to FastAPI."""
    action = st.session_state.dashboard.action
    try:
        st.session_state.notice = {"message": perform_action(action)}
    except httpx.HTTPStatusError as exc:
        message = (
            "Session is no longer active. Start a new session to continue."
            if exc.response.status_code == 409
            else "The API rejected the change. Check the current state and try again."
        )
        st.session_state.notice = {"message": message, "error": True}
    except (httpx.HTTPError, TypeError, ValueError, AttributeError):
        st.session_state.notice = {
            "message": "Could not confirm the change. Check session status.",
            "error": True,
        }


@st.fragment(run_every="15s")
def dashboard() -> None:
    try:
        snapshot = sessions()
        if not isinstance(snapshot, dict) or not snapshot.get("simulation_only"):
            snapshot = None
    except (httpx.HTTPError, ValueError):
        snapshot = None
    console(
        key="dashboard",
        data={
            "snapshot": snapshot,
            "notice": st.session_state.pop("notice", None),
            "sample": asset("../sample_logs/application_sample.log"),
        },
        on_action_change=handle_action,
        on_refresh_change=lambda: None,
    )


dashboard()
