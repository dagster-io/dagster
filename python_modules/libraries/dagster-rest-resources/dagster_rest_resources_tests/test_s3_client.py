import io
import logging
import re
from unittest.mock import Mock, patch

import httpx
import pytest
from dagster_rest_resources.s3_client import S3Client

_HTTPX_CLIENT_PATCH = "dagster_rest_resources.s3_client.httpx.Client"

_BASE_URL = "https://dagster.cloud/api"
_HEADERS = {"Dagster-Cloud-Api-Token": "test-token"}


class TestUpload:
    @patch(_HTTPX_CLIENT_PATCH)
    def test_upload(self, MockClient):
        mock_http = MockClient.return_value.__enter__.return_value
        presigned_url_response = Mock()
        presigned_url_response.json.return_value = {
            "url": "https://s3.amazonaws.com/bucket",
            "fields": {"key": "uploads/test-key"},
        }
        upload_response = Mock()
        mock_http.post.side_effect = [presigned_url_response, upload_response]
        f = io.BytesIO(b"test content")

        S3Client(base_url=_BASE_URL, headers=_HEADERS).upload("test-key", None, f)

        mock_http.post.assert_any_call(
            url=f"{_BASE_URL}/gen_artifact_post",
            headers=_HEADERS,
            json={"key": "test-key"},
        )
        mock_http.post.assert_called_with(
            "https://s3.amazonaws.com/bucket",
            data={"key": "uploads/test-key"},
            files={"file": f},
        )
        presigned_url_response.raise_for_status.assert_called_once()
        upload_response.raise_for_status.assert_called_once()

    @patch(_HTTPX_CLIENT_PATCH)
    def test_with_deployment(self, MockClient):
        mock_http = MockClient.return_value.__enter__.return_value
        presigned_url_response = Mock()
        presigned_url_response.json.return_value = {
            "url": "https://s3.amazonaws.com/bucket",
            "fields": {},
        }
        mock_http.post.side_effect = [presigned_url_response, Mock()]

        S3Client(base_url=_BASE_URL, headers=_HEADERS).upload(
            "test-key", "prod", io.BytesIO(b"test content")
        )

        mock_http.post.assert_any_call(
            url=f"{_BASE_URL}/gen_artifact_post",
            headers={**_HEADERS, "Dagster-Cloud-Deployment": "prod"},
            json={"key": "test-key"},
        )

    @patch(_HTTPX_CLIENT_PATCH)
    def test_presigned_url_failure_raises(self, MockClient):
        mock_http = MockClient.return_value.__enter__.return_value
        mock_http.post.return_value.raise_for_status.side_effect = Exception("403 Forbidden")

        with pytest.raises(Exception, match="403 Forbidden"):
            S3Client(base_url=_BASE_URL, headers=_HEADERS).upload("test-key", None, io.BytesIO(b""))

    @patch(_HTTPX_CLIENT_PATCH)
    def test_upload_failure_raises(self, MockClient):
        mock_http = MockClient.return_value.__enter__.return_value
        presigned_url_response = Mock()
        presigned_url_response.json.return_value = {
            "url": "https://s3.amazonaws.com/bucket",
            "fields": {},
        }
        upload_response = Mock()
        upload_response.raise_for_status.side_effect = Exception("403 Forbidden")
        mock_http.post.side_effect = [presigned_url_response, upload_response]

        with pytest.raises(Exception, match="403 Forbidden"):
            S3Client(base_url=_BASE_URL, headers=_HEADERS).upload("test-key", None, io.BytesIO(b""))


class TestDownload:
    @patch(_HTTPX_CLIENT_PATCH)
    def test_download(self, MockClient):
        mock_http = MockClient.return_value.__enter__.return_value
        presigned_url_response = Mock()
        presigned_url_response.json.return_value = {
            "url": "https://s3.amazonaws.com/bucket/test-key"
        }
        mock_http.post.return_value = presigned_url_response
        download_response = Mock()
        download_response.content = b"test content"
        mock_http.get.return_value = download_response

        result = S3Client(base_url=_BASE_URL, headers=_HEADERS).download("test-key", None)

        assert result == b"test content"
        mock_http.post.assert_called_once_with(
            url=f"{_BASE_URL}/gen_artifact_get",
            headers=_HEADERS,
            json={"key": "test-key"},
        )
        mock_http.get.assert_called_once_with(url="https://s3.amazonaws.com/bucket/test-key")
        download_response.raise_for_status.assert_called_once()

    @patch(_HTTPX_CLIENT_PATCH)
    def test_with_deployment(self, MockClient):
        mock_http = MockClient.return_value.__enter__.return_value
        presigned_url_response = Mock()
        presigned_url_response.json.return_value = {
            "url": "https://s3.amazonaws.com/bucket/test-key"
        }
        mock_http.post.return_value = presigned_url_response

        S3Client(base_url=_BASE_URL, headers=_HEADERS).download("test-key", "prod")

        mock_http.post.assert_called_once_with(
            url=f"{_BASE_URL}/gen_artifact_get",
            headers={**_HEADERS, "Dagster-Cloud-Deployment": "prod"},
            json={"key": "test-key"},
        )

    @patch(_HTTPX_CLIENT_PATCH)
    def test_presigned_url_failure_raises(self, MockClient):
        mock_http = MockClient.return_value.__enter__.return_value
        mock_http.post.return_value.raise_for_status.side_effect = Exception("403 Forbidden")

        with pytest.raises(Exception, match="403 Forbidden"):
            S3Client(base_url=_BASE_URL, headers=_HEADERS).download("test-key", None)

    @patch(_HTTPX_CLIENT_PATCH)
    def test_download_failure_raises(self, MockClient):
        mock_http = MockClient.return_value.__enter__.return_value
        presigned_url_response = Mock()
        presigned_url_response.json.return_value = {
            "url": "https://s3.amazonaws.com/bucket/test-key"
        }
        mock_http.post.return_value = presigned_url_response
        download_response = Mock()
        download_response.raise_for_status.side_effect = Exception("403 Forbidden")
        mock_http.get.return_value = download_response

        with pytest.raises(Exception, match="403 Forbidden"):
            S3Client(base_url=_BASE_URL, headers=_HEADERS).download("test-key", None)


_SECRET = "SECRETTOKEN"
_PRESIGNED_URL = f"https://s3.amazonaws.com/bucket/key?X-Amz-Security-Token={_SECRET}"


# S3 repeats the signed query string in this error body
_S3_ERROR_BODY = (
    "<Error><Code>SignatureDoesNotMatch</Code><Message>Signature mismatch.</Message>"
    f"<CanonicalRequest>GET\n/key\nX-Amz-Security-Token={_SECRET}</CanonicalRequest>"
    "<RequestId>REQ123</RequestId></Error>"
).encode()
_PROXY_ERROR_BODY = f"<html>blocked {_PRESIGNED_URL}</html>".encode()


def _presigned_get_transport(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/gen_artifact_get"):
        return httpx.Response(200, json={"url": _PRESIGNED_URL})
    if request.headers.get("fail") == "connect":
        raise httpx.ConnectError(f"could not connect to {request.url}", request=request)
    if request.headers.get("fail") == "redirect":
        return httpx.Response(307, headers={"Location": _PRESIGNED_URL}, content=_S3_ERROR_BODY)
    if request.headers.get("fail") == "proxy":
        return httpx.Response(403, content=_PROXY_ERROR_BODY)
    return httpx.Response(403, content=_S3_ERROR_BODY)


class TestDownloadRedactsPresignedUrl:
    @pytest.mark.parametrize(
        "fail, error_type, expected_body",
        [
            (
                "status",
                httpx.HTTPStatusError,
                "Code: SignatureDoesNotMatch, Message: Signature mismatch., RequestId: REQ123",
            ),
            (
                "proxy",
                httpx.HTTPStatusError,
                f"non-S3 error body removed ({len(_PROXY_ERROR_BODY)} bytes)",
            ),
            (
                "redirect",
                httpx.HTTPStatusError,
                "Code: SignatureDoesNotMatch, Message: Signature mismatch., RequestId: REQ123",
            ),
            ("connect", httpx.ConnectError, None),
        ],
    )
    def test_error_and_logs(self, fail, error_type, expected_body, caplog):
        real_client = httpx.Client(
            transport=httpx.MockTransport(_presigned_get_transport),
            headers={"fail": fail},
            # Reads `text` before the error is raised, so httpx caches the decoded body.
            event_hooks={"response": [lambda response: response.read() and response.text]},
        )

        with (
            patch(_HTTPX_CLIENT_PATCH, return_value=real_client),
            caplog.at_level(logging.INFO, logger="httpx"),
            pytest.raises(error_type) as exc_info,
        ):
            S3Client(base_url=_BASE_URL, headers=_HEADERS).download("test-key", None)

        assert _SECRET not in str(exc_info.value)
        # nothing of the query string follows the marker
        assert re.search(r"/bucket/key\?<redacted>(['\s]|$)", str(exc_info.value))
        assert exc_info.value.__cause__ is None
        assert exc_info.value.__context__ is None
        assert str(exc_info.value.request.url) == "https://s3.amazonaws.com/bucket/key?redacted"
        assert _SECRET not in caplog.text
        if expected_body is not None:
            assert "/bucket/key?<redacted>" in caplog.text
            assert exc_info.value.response.text == expected_body
            assert exc_info.value.response.history == []
            assert _SECRET not in exc_info.value.response.headers.get("Location", "")
            assert exc_info.value.response.next_request is None

    @pytest.mark.parametrize(
        "msg, args, expected_message",
        [
            (
                'HTTP Request: %s %s "%s %d %s"',
                ("GET", httpx.URL(_PRESIGNED_URL), "HTTP/1.1", 403, "Forbidden"),
                'HTTP Request: GET https://s3.amazonaws.com/bucket/key?<redacted> "HTTP/1.1 403'
                ' Forbidden"',
            ),
            (
                "GET %(url)s %(count)d",
                ({"url": _PRESIGNED_URL, "count": 1},),
                "GET https://s3.amazonaws.com/bucket/key?<redacted> 1",
            ),
            (f"GET {_PRESIGNED_URL}", (), "GET https://s3.amazonaws.com/bucket/key?<redacted>"),
            # the URL is split between the format string and an argument
            (
                "GET %s?%s",
                ("/bucket/key", f"X-Amz-Security-Token={_SECRET}"),
                "GET /bucket/key?X-Amz-Security-Token=<redacted>",
            ),
            # httpx.URL has the query string in its repr as well
            (
                "GET %r",
                (httpx.URL(_PRESIGNED_URL),),
                "GET URL('https://s3.amazonaws.com/bucket/key?<redacted>')",
            ),
            # one placeholder and two arguments, so the record cannot be formatted
            ("GET %s", (_PRESIGNED_URL, "extra"), None),
        ],
    )
    def test_log_filter_redacts_record_without_formatting_it(self, msg, args, expected_message):
        record = self._filter_record_during_download(msg, args)

        if expected_message is None:
            assert _SECRET not in repr(record.args)
            with pytest.raises(TypeError):
                record.getMessage()
        else:
            assert record.getMessage() == expected_message

    def test_log_filter_keeps_message_object_with_no_query_string(self):
        msg = {"event": "request"}

        record = self._filter_record_during_download(msg, ())

        assert record.msg is msg

    def _filter_record_during_download(self, msg, args) -> logging.LogRecord:
        logger = logging.getLogger("httpx")
        filtered = []

        def filter_record(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/gen_artifact_get"):
                return httpx.Response(200, json={"url": _PRESIGNED_URL})
            record = logger.makeRecord(logger.name, logging.WARNING, "f", 1, msg, args, None)
            filtered.append((logger.filter(record), record))
            return httpx.Response(200, content=b"data")

        real_client = httpx.Client(transport=httpx.MockTransport(filter_record))

        with patch(_HTTPX_CLIENT_PATCH, return_value=real_client):
            result = S3Client(base_url=_BASE_URL, headers=_HEADERS).download("test-key", None)

        assert result == b"data"
        [(keep_record, record)] = filtered
        assert keep_record
        return record

    def test_logs_of_other_requests_are_unchanged(self, caplog):
        with caplog.at_level(logging.INFO, logger="httpx"):
            logging.getLogger("httpx").info("HTTP Request: GET https://example.com/?a=b")

        assert "https://example.com/?a=b" in caplog.text
