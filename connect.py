"""Single-user loopback dashboard. Only fixed provider commands can run."""

import json
import os
import secrets
import subprocess
import threading
import webbrowser
from collections import Counter
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from shutil import which
from tempfile import TemporaryDirectory

from build_demo import render

LOGIN = {
    "aws": ["aws", "sso", "login", "--profile", "cloudpilot"],
    "azure": ["az", "login", "--allow-no-subscriptions", "--output", "none"],
    "gcp": ["gcloud", "auth", "login", "--quiet"],
}
CHECK = {
    "aws": [
        "aws",
        "sts",
        "get-caller-identity",
        "--profile",
        "cloudpilot",
        "--query",
        "Account",
        "--output",
        "json",
        "--no-cli-pager",
    ],
    "azure": ["az", "account", "show", "--query", "user.name", "--output", "json"],
    "gcp": [
        "gcloud",
        "auth",
        "list",
        "--filter=status:ACTIVE",
        "--format=json(account)",
    ],
}
# Validate usable credentials without capturing token output.
VALIDATE = {
    "azure": ["az", "account", "get-access-token", "--output", "none"],
    "gcp": ["gcloud", "auth", "print-access-token"],
}


def verify(provider, login, env):
    def run(command, capture=False):
        return subprocess.run(
            command,
            env=env,
            check=True,
            timeout=240 if command == LOGIN[provider] else 40,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
            text=True,
        ).stdout

    if login:
        run(LOGIN[provider])
    if provider in VALIDATE:
        run(VALIDATE[provider])
    result = json.loads(run(CHECK[provider], capture=True))
    if provider == "gcp":
        if not isinstance(result, list) or len(result) != 1:
            raise ValueError
        result = result[0]["account"]
    if not isinstance(result, str) or not result.strip() or len(result) > 256:
        raise ValueError
    return {"identity": result, "checked": datetime.now(UTC).isoformat()}


# Query state strings only. Never return names, labels or resource IDs.
HEALTH = {
    "aws": {
        "EC2 instances": [
            "aws",
            "ec2",
            "describe-instances",
            "--query",
            "Reservations[].Instances[].State.Name",
            "--profile",
            "cloudpilot",
            "--output",
            "json",
            "--no-cli-pager",
        ],
        "CloudWatch metric alarms": [
            "aws",
            "cloudwatch",
            "describe-alarms",
            "--query",
            "MetricAlarms[].StateValue",
            "--profile",
            "cloudpilot",
            "--output",
            "json",
            "--no-cli-pager",
        ],
    },
    "azure": {
        "Virtual machines": [
            "az",
            "vm",
            "list",
            "--show-details",
            "--query",
            "[].powerState",
            "--output",
            "json",
        ]
    },
    "gcp": {
        "Compute instances": [
            "gcloud",
            "compute",
            "instances",
            "list",
            "--quiet",
            "--format=json(status)",
        ]
    },
}


def health(provider, env):
    groups = {}
    for name, command in HEALTH[provider].items():
        try:
            output = subprocess.run(
                command,
                env=env,
                timeout=40,
                check=True,
                text=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            values = json.loads(output.stdout)
            if not isinstance(values, list):
                raise TypeError
            if provider == "gcp":
                values = [row["status"] for row in values]
            if not all(
                isinstance(value, str) and 0 < len(value) <= 64 for value in values
            ):
                raise ValueError
            groups[name] = dict(Counter(values))
        except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
            groups[name] = None
    return groups


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, status, data, mime="application/json"):
        body = data.encode() if isinstance(data, str) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if (
            self.headers.get("Host") != self.server.host
            or self.path != self.server.path
        ):
            return self.respond(404, {})
        # Only expose availability flags, never paths or configuration values.
        setup = {
            provider: which(command[0], path=self.server.env.get("PATH")) is not None
            for provider, command in LOGIN.items()
        }
        setup["projectConfigured"] = bool(self.server.env.get("CLOUDSDK_CORE_PROJECT"))
        self.respond(200, render(self.server.key, setup), "text/html")

    def do_POST(self):
        if (
            self.headers.get("Host") != self.server.host
            or self.headers.get("Origin") != "http://" + self.server.host
            or self.headers.get("X-CloudPilot") != self.server.key
        ):
            return self.respond(403, {})
        parts = self.path.split("/")
        if (
            len(parts) != 3
            or parts[1] not in ("login", "check", "health")
            or parts[2] not in LOGIN
        ):
            return self.respond(404, {})
        _, action, provider = parts
        if (
            action == "health"
            and provider == "gcp"
            and not self.server.env.get("CLOUDSDK_CORE_PROJECT")
        ):
            return self.respond(400, {
                "error": "Set CLOUDPILOT_GCP_PROJECT and restart CloudPilot before reading resources."
            })
        if not self.server.lock.acquire(blocking=False):
            return self.respond(409, {"error": "Finish the current sign-in first."})
        try:
            result = verify(provider, action == "login", self.server.env)
            if action == "health":
                result["health"] = health(provider, self.server.env)
        except FileNotFoundError:
            return self.respond(
                503, {"error": "Install the provider CLI and restart CloudPilot."}
            )
        except subprocess.TimeoutExpired:
            return self.respond(504, {"error": "Sign-in timed out. Try again."})
        except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
            return self.respond(
                401,
                {"error": "Could not verify identity. Check setup and sign in again."},
            )
        finally:
            self.server.lock.release()
        self.respond(200, result)


def make_server(directory):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = False
    server.host = f"127.0.0.1:{server.server_port}"
    server.path = "/" + secrets.token_urlsafe(32)
    server.key = secrets.token_urlsafe(32)
    server.lock = threading.Lock()
    server.env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("AWS_", "AZURE_", "CLOUDSDK_", "GOOGLE_"))
    }
    server.env.update(
        AZURE_CONFIG_DIR=os.path.join(directory, "azure"),
        AZURE_CORE_LOGIN_EXPERIENCE_V2="off",
        CLOUDSDK_CONFIG=os.path.join(directory, "gcloud"),
        AWS_EC2_METADATA_DISABLED="true",
    )
    project = os.environ.get("CLOUDPILOT_GCP_PROJECT", "").strip()
    if project:
        server.env["CLOUDSDK_CORE_PROJECT"] = project
    return server


if __name__ == "__main__":
    with TemporaryDirectory() as directory, make_server(directory) as server:
        url = "http://" + server.host + server.path + "#accounts"
        print("Private dashboard URL (do not share)", url, flush=True)
        webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
