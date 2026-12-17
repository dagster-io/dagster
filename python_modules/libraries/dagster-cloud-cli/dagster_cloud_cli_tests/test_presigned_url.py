import logging
import re
import socket
from unittest import mock

import pytest
import requests
from dagster_cloud_cli.core import artifacts
from dagster_cloud_cli.core.headers.auth import DagsterCloudInstanceScope
from dagster_cloud_cli.core.pex_builder import pex_registry
from dagster_cloud_cli.core.presigned_url import PresignedUrl
from requests.adapters import HTTPAdapter
from urllib3.exceptions import MaxRetryError
from urllib3.util.retry import Retry

SECRET = "SECRETTOKEN"
PRESIGNED_PATH = f"/bucket/key?X-Amz-Credential=ASIAKEY&X-Amz-Security-Token={SECRET}"
PRESIGNED_URL = f"https://s3.amazonaws.com{PRESIGNED_PATH}"
# S3 repeats the signed query string in this error body
S3_ERROR_BODY = (
    "<Error><Code>SignatureDoesNotMatch</Code><Message>Signature mismatch.</Message>"
    f"<CanonicalRequest>GET\n/key\nX-Amz-Security-Token={SECRET}</CanonicalRequest>"
    "<RequestId>REQ123</RequestId></Error>"
).encode()
PROXY_ERROR_BODY = f"<html>proxy could not reach {PRESIGNED_URL}</html>".encode()


def _failed_response(content: bytes = S3_ERROR_BODY) -> requests.Response:
    response = requests.Response()
    response.status_code = 403
    response.reason = "Forbidden"
    response.url = PRESIGNED_URL
    response._content = content  # noqa: SLF001
    return response


def _raise_connection_error(*args, **kwargs):
    # requests raises its ConnectionError while handling the urllib3 error
    try:
        raise MaxRetryError(pool=None, url=PRESIGNED_PATH, reason=Exception("proxy failed"))  # type: ignore
    except MaxRetryError as e:
        raise requests.ConnectionError(e, request=requests.Request("GET", PRESIGNED_URL).prepare())


def _assert_redacted(error: BaseException):
    assert SECRET not in str(error)
    # nothing of the query string follows the marker
    assert re.search(r"/bucket/key\?<redacted>(\s|$)", str(error))
    assert error.__cause__ is None
    assert error.__context__ is None
    request = getattr(error, "request", None)
    if request is not None:
        assert SECRET not in request.url


def test_presigned_url_string_forms_are_redacted():
    url = PresignedUrl(PRESIGNED_URL)

    assert str(url) == "https://s3.amazonaws.com/bucket/key?<redacted>"
    assert SECRET not in repr(url)
    assert SECRET not in f"{url}"


@pytest.mark.parametrize("use_session", [True, False])
def test_request_sends_to_the_real_url(use_session):
    session = mock.MagicMock() if use_session else None
    ok_response = requests.Response()
    ok_response.status_code = 200
    ok_response._content = b"body"  # noqa: SLF001

    with mock.patch.object(requests, "put", return_value=ok_response) as module_put:
        put = session.put if session else module_put
        put.return_value = ok_response
        response = PresignedUrl(PRESIGNED_URL).request("PUT", session=session, data=b"x")

    put.assert_called_once_with(PRESIGNED_URL, data=b"x")
    assert response.content == b"body"
    assert response.url == "https://s3.amazonaws.com/bucket/key?<redacted>"


def test_request_redacts_request_url_of_response():
    ok_response = requests.Response()
    ok_response.status_code = 200
    ok_response.request = requests.Request("GET", PRESIGNED_URL).prepare()
    ok_response.history = [_failed_response()]

    with mock.patch.object(requests, "get", return_value=ok_response):
        response = PresignedUrl(PRESIGNED_URL).request("GET")

    assert response.request.url == "https://s3.amazonaws.com/bucket/key?<redacted>"
    assert response.history == []


def _closed_local_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_request_redacts_urllib3_retry_logs(caplog):
    session = requests.Session()
    session.mount("http://", HTTPAdapter(max_retries=Retry(total=2, backoff_factor=0)))
    url = f"http://127.0.0.1:{_closed_local_port()}{PRESIGNED_PATH}"

    with (
        caplog.at_level(logging.DEBUG, logger="urllib3"),
        pytest.raises(requests.ConnectionError) as exc_info,
    ):
        PresignedUrl(url).request("PUT", session=session, data=b"x")

    _assert_redacted(exc_info.value)
    assert "Retrying" in caplog.text
    assert "/bucket/key?<redacted>" in caplog.text
    assert SECRET not in caplog.text


@pytest.fixture
def urllib3_logger_created_later():
    name = "urllib3.created_after_import"
    yield logging.getLogger(name)
    del logging.root.manager.loggerDict[name]


def _log_then_raise_connection_error(logger: logging.Logger, msg: str, *args):
    def side_effect(url, **kwargs):
        logger.warning(msg, *args)
        _raise_connection_error()

    return side_effect


def test_request_redacts_logs_of_urllib3_logger_created_later(urllib3_logger_created_later, caplog):
    with (
        caplog.at_level(logging.WARNING, logger="urllib3"),
        mock.patch.object(
            requests,
            "get",
            side_effect=_log_then_raise_connection_error(
                urllib3_logger_created_later, "Retrying: %s", PRESIGNED_PATH
            ),
        ),
        pytest.raises(requests.ConnectionError),
    ):
        PresignedUrl(PRESIGNED_URL).request("GET")

    assert "Retrying: /bucket/key?<redacted>" in caplog.text
    assert SECRET not in caplog.text


SIGV4_QUERY = f"X-Amz-Credential=ASIAKEY&X-Amz-Security-Token={SECRET}"
OLD_STYLE_QUERY = f"AWSAccessKeyId=AKIAKEY&Signature={SECRET}&x-amz-security-token={SECRET}"


class _UrlOnlyInRepr:
    def __str__(self) -> str:
        return "obj"

    def __repr__(self) -> str:
        return f"<obj {PRESIGNED_PATH}>"


@pytest.mark.parametrize(
    "msg, args, expected_message",
    [
        ("Retrying %s", (PRESIGNED_PATH,), "Retrying /bucket/key?<redacted>"),
        (
            "Retrying %(url)s %(count)d",
            ({"url": PRESIGNED_PATH, "count": 1},),
            "Retrying /bucket/key?<redacted> 1",
        ),
        (f"Retrying {PRESIGNED_PATH}", (), "Retrying /bucket/key?<redacted>"),
        # the URL is split between the format string and an argument
        (
            "PUT %s?%s",
            ("/bucket/key", SIGV4_QUERY),
            "PUT /bucket/key?X-Amz-Credential=<redacted>&X-Amz-Security-Token=<redacted>",
        ),
        (
            "PUT %s?%s",
            ("/bucket/key", OLD_STYLE_QUERY),
            "PUT /bucket/key?AWSAccessKeyId=<redacted>&Signature=<redacted>"
            "&x-amz-security-token=<redacted>",
        ),
        ("retry %r", (_UrlOnlyInRepr(),), "retry <obj /bucket/key?<redacted>>"),
        # one placeholder and two arguments, so the record cannot be formatted
        ("Retrying %s", (PRESIGNED_PATH, "extra"), None),
    ],
)
def test_log_filter_redacts_record_without_formatting_it(msg, args, expected_message):
    record = _filter_record_during_request(msg, args)

    if expected_message is None:
        assert SECRET not in repr(record.args)
        with pytest.raises(TypeError):
            record.getMessage()
    else:
        assert record.getMessage() == expected_message


def test_log_filter_keeps_message_object_with_no_query_string():
    msg = {"event": "retry"}

    record = _filter_record_during_request(msg, ())

    assert record.msg is msg


def _filter_record_during_request(msg, args) -> logging.LogRecord:
    logger = logging.getLogger("urllib3.connectionpool")
    filtered = []

    def filter_record(url, **kwargs):
        record = logger.makeRecord(logger.name, logging.WARNING, "f", 1, msg, args, None)
        filtered.append((logger.filter(record), record))
        response = requests.Response()
        response.status_code = 200
        return response

    with mock.patch.object(requests, "get", side_effect=filter_record):
        PresignedUrl(PRESIGNED_URL).request("GET")

    [(keep_record, record)] = filtered
    assert keep_record
    return record


@pytest.mark.parametrize("query", [SIGV4_QUERY, OLD_STYLE_QUERY], ids=["SigV4", "old-style"])
def test_request_redacts_each_signed_url_style(query):
    url = f"https://s3.amazonaws.com/bucket/key?{query}"
    failed_response = _failed_response()
    failed_response.url = url

    with mock.patch.object(requests, "get", return_value=failed_response):
        response = PresignedUrl(url).request("GET")

    assert str(PresignedUrl(url)) == "https://s3.amazonaws.com/bucket/key?<redacted>"
    with pytest.raises(requests.HTTPError) as exc_info:
        response.raise_for_status()
    _assert_redacted(exc_info.value)


def _redirect_response() -> requests.Response:
    response = requests.Response()
    response.status_code = 307
    response.headers["Location"] = PRESIGNED_URL
    response.history = [_failed_response()]
    next_request = requests.Request("GET", PRESIGNED_URL).prepare()
    response._next = next_request  # noqa: SLF001  # ty: ignore[missing-attribute]
    response.raw = mock.MagicMock(url=PRESIGNED_URL)
    return response


def _raise_too_many_redirects(*args, **kwargs):
    raise requests.TooManyRedirects("Exceeded 30 redirects.", response=_redirect_response())


@pytest.mark.parametrize(
    "head_kwargs",
    [
        {"return_value": _redirect_response()},
        {"side_effect": _raise_too_many_redirects},
    ],
    ids=["returned response", "response on a raised error"],
)
def test_request_redacts_redirect_response(head_kwargs):
    with mock.patch.object(requests, "head", **head_kwargs):
        try:
            response = PresignedUrl(PRESIGNED_URL).request("HEAD")
        except requests.TooManyRedirects as e:
            response = e.response

    assert response is not None
    assert response.headers["Location"] == "https://s3.amazonaws.com/bucket/key?<redacted>"
    assert response.url == "https://s3.amazonaws.com/bucket/key?<redacted>"
    assert response.history == []
    assert response.next is None
    assert response.raw is None


def test_urllib3_logs_of_other_requests_are_unchanged(caplog):
    with caplog.at_level(logging.WARNING, logger="urllib3"):
        logging.getLogger("urllib3.connectionpool").warning("Retrying: /path?a=b")

    assert "/path?a=b" in caplog.text


def _streaming_session() -> requests.Session:
    session = requests.Session()
    session.stream = True
    return session


@pytest.mark.parametrize(
    "request_kwargs",
    [{"stream": True}, {"session": _streaming_session()}],
    ids=["stream argument", "session that streams"],
)
def test_request_rejects_stream(request_kwargs):
    with (
        mock.patch.object(requests, "get") as mock_get,
        mock.patch.object(requests.Session, "get") as mock_session_get,
        pytest.raises(ValueError, match="stream=True"),
    ):
        PresignedUrl(PRESIGNED_URL).request("GET", **request_kwargs)

    mock_get.assert_not_called()
    mock_session_get.assert_not_called()


def test_request_redacts_connection_error():
    with (
        mock.patch.object(requests, "get", side_effect=_raise_connection_error),
        pytest.raises(requests.ConnectionError) as exc_info,
    ):
        PresignedUrl(PRESIGNED_URL).request("GET")

    _assert_redacted(exc_info.value)


@pytest.mark.parametrize(
    "content, expected_content",
    [
        (
            S3_ERROR_BODY,
            b"Code: SignatureDoesNotMatch, Message: Signature mismatch., RequestId: REQ123",
        ),
        (
            f"<Code>X</Code><Message>could not fetch {PRESIGNED_URL}</Message>".encode(),
            b"Code: X, Message: could not fetch https://s3.amazonaws.com/bucket/key?<redacted>",
        ),
        (
            PROXY_ERROR_BODY,
            f"non-S3 error body removed ({len(PROXY_ERROR_BODY)} bytes)".encode(),
        ),
        (b"", b""),
    ],
)
def test_request_redacts_failed_response(content, expected_content):
    with mock.patch.object(requests, "get", return_value=_failed_response(content)):
        response = PresignedUrl(PRESIGNED_URL).request("GET")

    assert response.status_code == 403
    assert response.content == expected_content
    with pytest.raises(requests.HTTPError) as exc_info:
        response.raise_for_status()
    _assert_redacted(exc_info.value)


@pytest.mark.parametrize(
    "make_get_kwargs, error_type",
    [
        (lambda: {"return_value": _failed_response()}, requests.HTTPError),
        (lambda: {"side_effect": _raise_connection_error}, requests.ConnectionError),
    ],
)
def test_download_artifact_redacts_presigned_url(tmp_path, make_get_kwargs, error_type):
    gen_url_response = mock.MagicMock()
    gen_url_response.json.return_value = {"url": PRESIGNED_URL}

    with (
        mock.patch.object(requests.Session, "post", return_value=gen_url_response),
        mock.patch.object(requests.Session, "get", **make_get_kwargs()),
        pytest.raises(error_type) as exc_info,
    ):
        artifacts.download_artifact(
            url="https://my-org.dagster.cloud",
            api_token="token",
            scope=DagsterCloudInstanceScope.ORGANIZATION,
            key="some-key",
            path=tmp_path / "artifact",
        )

    _assert_redacted(exc_info.value)


def _mock_pex_urls():
    client = mock.MagicMock()
    client.execute.return_value = {
        "data": {"generateServerlessPexUrl": [{"url": PRESIGNED_URL}, {"url": None}]}
    }
    return mock.patch.object(
        pex_registry.gql,
        "graphql_client_from_url",
        return_value=mock.MagicMock(__enter__=mock.MagicMock(return_value=client)),
    )


@pytest.mark.parametrize(
    "get_urls", [pex_registry.get_s3_urls_for_get, pex_registry.get_s3_urls_for_put]
)
def test_get_s3_urls_returns_presigned_urls(get_urls):
    with _mock_pex_urls():
        urls = get_urls("https://my-org.dagster.cloud", "token", ["a.pex", "b.pex"])

    assert urls is not None
    assert isinstance(urls[0], PresignedUrl)
    assert urls[1] is None


def test_get_cached_deps_details_redacts_presigned_url():
    with (
        _mock_pex_urls(),
        mock.patch.object(requests, "get", side_effect=_raise_connection_error),
        pytest.raises(requests.ConnectionError) as exc_info,
    ):
        pex_registry.get_cached_deps_details("https://my-org.dagster.cloud", "token", "hash", None)

    _assert_redacted(exc_info.value)


def test_upload_files_redacts_presigned_url_on_connection_error(tmp_path):
    filepath = tmp_path / "source.pex"
    filepath.write_text("content")

    with (
        _mock_pex_urls(),
        mock.patch.object(requests.Session, "put", side_effect=_raise_connection_error),
        pytest.raises(requests.ConnectionError) as exc_info,
    ):
        pex_registry.upload_files("https://my-org.dagster.cloud", "token", [str(filepath)])

    _assert_redacted(exc_info.value)


def test_upload_files_does_not_print_presigned_url_on_failed_response(tmp_path, capsys):
    filepath = tmp_path / "source.pex"
    filepath.write_text("content")

    with (
        _mock_pex_urls(),
        mock.patch.object(requests.Session, "put", return_value=_failed_response()),
    ):
        pex_registry.upload_files("https://my-org.dagster.cloud", "token", [str(filepath)])

    captured = capsys.readouterr()
    output = captured.out + captured.err
    assert "Upload failed" in output
    assert "SignatureDoesNotMatch" in output
    assert SECRET not in output
