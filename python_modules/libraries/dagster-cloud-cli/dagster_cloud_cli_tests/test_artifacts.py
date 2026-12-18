import json
import logging
import os
import threading
from collections import defaultdict, deque
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import pytest
import requests
from dagster_cloud_cli.core import artifacts
from dagster_cloud_cli.core.headers.auth import DagsterCloudInstanceScope

SECRET = "SECRETTOKEN"


class _ScriptedServer:
    """Local HTTP server that answers each path with a queued (status, body) sequence."""

    def __init__(self):
        self.responses: dict[str, deque[tuple[int, bytes]]] = defaultdict(deque)
        self.requests: list[tuple[str, str, bytes]] = []
        scripted = self

        class Handler(BaseHTTPRequestHandler):
            def _respond(self):
                path = self.path.split("?")[0]
                length = int(self.headers.get("Content-Length") or 0)
                scripted.requests.append((self.command, path, self.rfile.read(length)))
                queued = scripted.responses[path]
                # 404 is not retried, so an unscripted request fails fast
                status, body = queued.popleft() if queued else (404, b"unscripted request")
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = _respond
            do_POST = _respond

            def log_message(self, format, *args):  # noqa: A002
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"

    def add(self, path: str, *responses: tuple[int, bytes]) -> None:
        self.responses[path].extend(responses)

    def paths_requested(self) -> list[str]:
        return [path for _, path, _ in self.requests]

    def __enter__(self):
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def server() -> Iterator[_ScriptedServer]:
    with _ScriptedServer() as s:
        yield s


# ##### TESTS


def test_download_organization_artifact_passes_api_token(monkeypatch, tmp_path):
    monkeypatch.delenv("DAGSTER_CLOUD_API_TOKEN", raising=False)
    dest = tmp_path / "manifest.json"
    with (
        patch.object(artifacts, "download_artifact") as mock_download,
        patch.object(artifacts, "get_user_token", return_value="config-token"),
    ):
        artifacts.download_organization_artifact(
            key="some-key",
            path=dest,
            organization="my-org",
            api_token="passed-token",
        )

    assert mock_download.call_args.kwargs["api_token"] == "passed-token"


def test_download_artifact_retries_transient_errors(server, tmp_path, caplog):
    presigned_url = f"{server.url}/bucket/key?X-Amz-Security-Token={SECRET}"
    server.add("/gen_artifact_get", (503, b""), (200, json.dumps({"url": presigned_url}).encode()))
    server.add("/bucket/key", (503, b""), (200, b"state"))
    dest = tmp_path / "artifact"

    with caplog.at_level(logging.DEBUG, logger="urllib3"):
        _download(server, dest)

    assert dest.read_bytes() == b"state"
    assert server.paths_requested() == [
        "/gen_artifact_get",
        "/gen_artifact_get",
        "/bucket/key",
        "/bucket/key",
    ]
    # urllib3 logs the URL of each retried request
    assert "/bucket/key?<redacted>" in caplog.text
    assert SECRET not in caplog.text


def test_upload_artifact_retries_transient_errors(server, tmp_path):
    payload = {"url": f"{server.url}/upload", "fields": {"key": "some-key"}}
    server.add("/gen_artifact_post", (503, b""), (200, json.dumps(payload).encode()))
    server.add("/upload", (500, b""), (204, b""))
    src = tmp_path / "artifact"
    src.write_bytes(b"\x00\xffbinary-state")

    artifacts.upload_artifact(
        url=server.url,
        api_token="token",
        scope=DagsterCloudInstanceScope.DEPLOYMENT,
        key="some-key",
        path=src,
        deployment="prod",
    )

    assert server.paths_requested() == [
        "/gen_artifact_post",
        "/gen_artifact_post",
        "/upload",
        "/upload",
    ]
    # the retried upload resends the full file
    upload_bodies = [body for _, path, body in server.requests if path == "/upload"]
    assert all(b"\x00\xffbinary-state" in body for body in upload_bodies)


def test_download_artifact_gives_up_on_non_retryable_status(server, tmp_path):
    server.add("/gen_artifact_get", (403, b""))

    with pytest.raises(requests.HTTPError, match="403"):
        _download(server, tmp_path / "artifact")

    assert server.paths_requested() == ["/gen_artifact_get"]


def test_download_artifact_raises_http_error_when_retries_run_out(server, tmp_path, monkeypatch):
    monkeypatch.setattr(artifacts, "DEFAULT_RETRIES", 1)
    presigned_url = f"{server.url}/bucket/key?X-Amz-Security-Token={SECRET}"
    server.add("/gen_artifact_get", (200, json.dumps({"url": presigned_url}).encode()))
    server.add("/bucket/key", (503, b"<Error><Code>SlowDown</Code></Error>"), (503, b""))

    with pytest.raises(requests.HTTPError, match="503") as exc_info:
        _download(server, tmp_path / "artifact")

    assert SECRET not in str(exc_info.value)
    assert server.paths_requested() == ["/gen_artifact_get", "/bucket/key", "/bucket/key"]


def test_normalize_artifact_key_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = artifacts.normalize_artifact_key_path(
        tmp_path / "dagster" / ".." / "dbt" / "analytics" / "prod-state" / "manifest.json",
        key_prefix="org-scoped/",
    )
    expected = (
        f"org-scoped/{os.fspath(tmp_path / 'dbt' / 'analytics' / 'prod-state' / 'manifest.json')}"
    )
    assert key == expected
    assert ".." not in key

    # Clean relative keys stay relative across machines
    assert (
        artifacts.normalize_artifact_key_path(
            Path("dbt/analytics/prod-state/manifest.json"),
            key_prefix="prefix/",
        )
        == f"prefix/{os.fspath(Path('dbt/analytics/prod-state/manifest.json'))}"
    )
    assert artifacts.normalize_artifact_key_path(
        Path("dagster/../dbt/analytics/prod-state/manifest.json"),
    ) == os.fspath(Path("dbt/analytics/prod-state/manifest.json"))

    # Leading '..' segments cannot be removed lexically, so fall back to resolve()
    (tmp_path / "sub").mkdir()
    monkeypatch.chdir(tmp_path / "sub")
    leading = artifacts.normalize_artifact_key_path(Path("../dbt/prod-state/manifest.json"))
    assert ".." not in leading
    assert leading == os.fspath((tmp_path / "dbt" / "prod-state" / "manifest.json").resolve())

    # Symlinks crossed by '..' must resolve against the symlink target, not the link parent
    other_child = tmp_path / "other" / "child"
    other_child.mkdir(parents=True)
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    (repo_dir / "link").symlink_to(other_child)
    via_symlink = artifacts.normalize_artifact_key_path(
        repo_dir / "link" / ".." / "dbt" / "analytics" / "prod-state" / "manifest.json",
        key_prefix="org-scoped/",
    )
    expected_other = (
        tmp_path / "other" / "dbt" / "analytics" / "prod-state" / "manifest.json"
    ).resolve()
    assert via_symlink == f"org-scoped/{os.fspath(expected_other)}"
    assert os.fspath(repo_dir / "dbt") not in via_symlink


# ##### HELPERS


def _download(server: _ScriptedServer, dest) -> None:
    artifacts.download_artifact(
        url=server.url,
        api_token="token",
        scope=DagsterCloudInstanceScope.DEPLOYMENT,
        key="some-key",
        path=dest,
        deployment="prod",
    )
