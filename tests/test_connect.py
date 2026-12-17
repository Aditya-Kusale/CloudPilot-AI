import json
import subprocess
from threading import Thread
from unittest.mock import patch

import httpx
import pytest

import connect
from build_demo import render


@pytest.fixture
def local(tmp_path):
    with connect.make_server(str(tmp_path)) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with httpx.Client(
                base_url="http://" + server.host, trust_env=False
            ) as client:
                yield server, client
        finally:
            server.shutdown()
            thread.join()


def test_private_dashboard(local):
    server, client = local
    assert server.key not in render()
    assert client.get("/").status_code == 404
    assert client.get(server.path, headers={"Host": "evil.example"}).status_code == 404
    page = client.get(server.path)
    assert server.key in page.text
    assert page.headers["cache-control"] == "no-store"
    valid = {"Origin": "http://" + server.host, "X-CloudPilot": server.key}
    with patch("connect.verify") as verify:
        for headers in [
            {},
            {**valid, "Origin": "https://evil.example"},
            {**valid, "X-CloudPilot": "bad"},
        ]:
            assert client.post("/login/aws", headers=headers).status_code == 403
        assert client.post("/login/example", headers=valid).status_code == 404
        verify.assert_not_called()
        verify.side_effect = FileNotFoundError("sensitive")
        failure = client.post("/login/aws", headers=valid)
        assert failure.status_code == 503 and "sensitive" not in failure.text
        verify.side_effect = None
        verify.return_value = {"identity": "example"}
        assert client.post("/check/azure", headers=valid).json() == verify.return_value
        verify.assert_called_with("azure", False, server.env)


@pytest.mark.parametrize("provider", connect.LOGIN)
def test_cli_commands(provider):
    with patch("connect.subprocess.run") as run:
        run.return_value.stdout = json.dumps(
            [{"account": "alice"}] if provider == "gcp" else "alice"
        )
        result = connect.verify(provider, True, {})
        assert result["identity"] == "alice"
        assert run.call_args_list[0].args[0] == connect.LOGIN[provider]
        assert run.call_args_list[-1].args[0] == connect.CHECK[provider]
        for call in run.call_args_list[:-1]:
            assert call.kwargs["stdout"] == subprocess.DEVNULL
        run.reset_mock()
        run.return_value.stdout = "null"
        with pytest.raises(ValueError):
            connect.verify(provider, False, {})
        assert connect.LOGIN[provider] not in [
            call.args[0] for call in run.call_args_list
        ]
