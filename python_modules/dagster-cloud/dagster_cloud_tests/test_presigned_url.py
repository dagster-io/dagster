# ruff: noqa: SLF001
import re
from unittest import mock

import pytest
import requests
from dagster._core.storage.compute_log_manager import ComputeIOType
from dagster._serdes import pack_value
from dagster_cloud.api.dagster_cloud_api import (
    CheckSnapshotResult,
    FileFormat,
    SnapshotType,
    SnapshotUploadData,
)
from dagster_cloud.serverless.io_manager import ServerlessPresignedURLIOManager
from dagster_cloud.storage.compute_logs import CloudComputeLogManager
from dagster_cloud.workspace.user_code_launcher import DagsterCloudUserCodeLauncher
from dagster_cloud_cli.core.errors import DagsterCloudHTTPError
from upath import UPath
from urllib3.exceptions import MaxRetryError

SECRET = "SECRETTOKEN"
PRESIGNED_PATH = f"/bucket/key?X-Amz-Credential=ASIAKEY&X-Amz-Security-Token={SECRET}"
PRESIGNED_URL = f"https://s3.amazonaws.com{PRESIGNED_PATH}"
# S3 repeats the signed query string in this error body
S3_ERROR_BODY = (
    "<Error><Code>SignatureDoesNotMatch</Code><Message>Signature mismatch.</Message>"
    f"<CanonicalRequest>GET\n/key\nX-Amz-Security-Token={SECRET}</CanonicalRequest>"
    "<RequestId>REQ123</RequestId></Error>"
).encode()


def _failed_response() -> requests.Response:
    response = requests.Response()
    response.status_code = 403
    response.reason = "Forbidden"
    response.url = PRESIGNED_URL
    response._content = S3_ERROR_BODY
    return response


def _raise_connection_error(*args, **kwargs):
    # requests raises its ConnectionError while handling the urllib3 error
    try:
        raise MaxRetryError(pool=None, url=PRESIGNED_PATH, reason=Exception("proxy failed"))  # type: ignore
    except MaxRetryError as e:
        raise requests.ConnectionError(e)


def _assert_redacted(error: BaseException | None):
    assert error is not None
    # Nothing of the query string follows the marker. DagsterCloudHTTPError adds ": " and
    # the response body after the URL.
    assert re.search(r"/bucket/key\?<redacted>([\s:]|$)", str(error))
    while error is not None:
        assert SECRET not in str(error)
        error = error.__cause__ or error.__context__


def _gen_url_response():
    response = mock.MagicMock()
    response.json.return_value = {"url": PRESIGNED_URL}
    return response


def _io_manager() -> ServerlessPresignedURLIOManager:
    return ServerlessPresignedURLIOManager(
        api_url="https://my-org.agent.dagster.cloud",
        api_token="token",
        timeout=30,
        deployment_name="prod",
    )


def _io_manager_session_get(failure_kwargs: dict):
    """Returns the presigned URL from the API, then fails the GET request to S3."""

    def fake_get(url, **kwargs):
        if "gen_io_storage_url" in url:
            return _gen_url_response()
        return mock.MagicMock(**failure_kwargs)()

    return fake_get


# Each case builds its own response, because PresignedUrl.request changes the response.
@pytest.mark.parametrize(
    "make_failure_kwargs, error_type",
    [
        (lambda: {"return_value": _failed_response()}, requests.HTTPError),
        (lambda: {"side_effect": _raise_connection_error}, requests.ConnectionError),
    ],
)
@pytest.mark.parametrize(
    "http_method, call",
    [
        ("get", lambda manager, path: manager.load_from_path(mock.MagicMock(), path)),
        ("put", lambda manager, path: manager.dump_to_path(mock.MagicMock(), 1, path)),
        ("delete", lambda manager, path: manager.unlink(path)),
    ],
)
def test_serverless_io_manager_redacts_presigned_url(
    http_method, call, make_failure_kwargs, error_type
):
    failure_kwargs = make_failure_kwargs()
    manager = _io_manager()
    session = mock.MagicMock()
    session.get.side_effect = _io_manager_session_get(failure_kwargs)
    if http_method != "get":
        getattr(session, http_method).configure_mock(**failure_kwargs)
    manager._session = session

    with pytest.raises(error_type) as exc_info:
        call(manager, UPath("storage/run/step/result"))

    _assert_redacted(exc_info.value)


def test_serverless_io_manager_path_exists_redacts_presigned_url():
    manager = _io_manager()
    session = mock.MagicMock()
    session.get.return_value = _gen_url_response()
    session.head.side_effect = _raise_connection_error
    manager._session = session

    with pytest.raises(requests.ConnectionError) as exc_info:
        manager.path_exists(UPath("storage/run/step/result"))

    _assert_redacted(exc_info.value)


def test_compute_log_upload_redacts_presigned_url(tmp_path):
    log_file = tmp_path / "log.out"
    log_file.write_text("logs")

    manager = CloudComputeLogManager(local_dir=str(tmp_path))
    instance = mock.MagicMock()
    instance.requests_managed_retries_session.get.return_value = _gen_url_response()

    with (
        mock.patch.object(
            CloudComputeLogManager,
            "_instance",
            new_callable=mock.PropertyMock,
            return_value=instance,
        ),
        mock.patch.object(
            manager.local_manager, "get_captured_local_path", return_value=str(log_file)
        ),
        mock.patch.object(manager._upload_session, "put", side_effect=_raise_connection_error),
        pytest.raises(requests.ConnectionError) as exc_info,
        log_file.open("rb") as data,
    ):
        manager._upload_file_obj(data, ["run", "step"], ComputeIOType.STDOUT)

    _assert_redacted(exc_info.value)


@pytest.mark.parametrize(
    "make_failure_kwargs, error_type",
    [
        (lambda: {"return_value": _failed_response()}, DagsterCloudHTTPError),
        (lambda: {"side_effect": _raise_connection_error}, requests.ConnectionError),
    ],
)
def test_snapshot_upload_redacts_presigned_url(make_failure_kwargs, error_type):
    failure_kwargs = make_failure_kwargs()
    check_snapshot_response = mock.MagicMock()
    check_snapshot_response.json.return_value = pack_value(
        CheckSnapshotResult(
            stored_snapshot=None,
            upload_data=SnapshotUploadData(
                sha1="sha1",
                format=FileFormat.JSON,
                uri="s3://bucket/key",
                presigned_put_url=PRESIGNED_URL,
                id="id",
                type=SnapshotType.JOB,
            ),
        )
    )
    launcher = mock.MagicMock()
    launcher._instance.requests_managed_retries_session.get.return_value = check_snapshot_response
    launcher._instance.requests_managed_retries_session_for_presigned_url_puts.put.configure_mock(
        **failure_kwargs
    )

    with pytest.raises(error_type) as exc_info:
        DagsterCloudUserCodeLauncher._ensure_snapshot_uploaded(
            launcher, "prod", SnapshotType.JOB, "{}"
        )

    _assert_redacted(exc_info.value)
