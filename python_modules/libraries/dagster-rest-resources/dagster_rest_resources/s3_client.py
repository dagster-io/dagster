import logging
import re
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, BinaryIO

import httpx

# The "?" that starts a query string and everything after it, up to the first whitespace,
# quote, parenthesis or angle bracket. Those characters end a URL inside an error message.
_URL_QUERY_STRING_REGEX = re.compile(r"\?[^\s'\"()<>]+")
# A signing parameter name, "=" (or its percent-encoded form) and the value, up to the
# next "&". This matches a parameter that appears apart from the rest of the URL.
_SIGNING_PARAM_REGEX = re.compile(
    r"\b(X-Amz-[A-Za-z-]+|AWSAccessKeyId|Signature)(=|%3D)[^&\s'\"()<>]+", re.IGNORECASE
)
_S3_ERROR_FIELD_REGEX = re.compile(r"<(Code|Message|RequestId)>([^<]*)</\1>")

_presigned_request_in_progress: ContextVar[bool] = ContextVar(
    "presigned_request_in_progress", default=False
)


def _redact_query_strings(text: str) -> str:
    text = _URL_QUERY_STRING_REGEX.sub("?<redacted>", text)
    return _SIGNING_PARAM_REGEX.sub(r"\1\2<redacted>", text)


def _trim_error_body(body: bytes) -> bytes:
    """The body of a failed response can repeat the query string, for example in an S3
    SignatureDoesNotMatch error or a proxy's error page. Keep only the S3 fields needed
    to debug the failure.
    """
    fields = _S3_ERROR_FIELD_REGEX.findall(body.decode(errors="ignore"))
    if fields:
        return _redact_query_strings(
            ", ".join(f"{name}: {value}" for name, value in fields)
        ).encode()
    if body:
        return f"non-S3 error body removed ({len(body)} bytes)".encode()
    return b""


class _RedactedLogValue:
    """Replaces a log argument that has a URL query string. A log format string can use
    the argument with `%s` or with `%r`.
    """

    def __init__(self, str_text: str, repr_text: str):
        self._str = str_text
        self._repr = repr_text

    def __str__(self) -> str:
        return self._str

    def __repr__(self) -> str:
        return self._repr


def _redact_log_value(value: Any) -> Any:
    """Returns `value` unchanged unless its `str` or `repr` form has a URL query string."""
    str_text, repr_text = str(value), repr(value)
    redacted_str, redacted_repr = _redact_query_strings(str_text), _redact_query_strings(repr_text)
    if (redacted_str, redacted_repr) == (str_text, repr_text):
        return value
    return _RedactedLogValue(redacted_str, redacted_repr)


class _RedactPresignedUrlLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if _presigned_request_in_progress.get():
            # Redact each argument separately. Formatting the record here could raise,
            # and that error would fail the request.
            if isinstance(record.args, Mapping):
                record.args = {k: _redact_log_value(v) for k, v in record.args.items()}
            elif record.args:
                record.args = tuple(_redact_log_value(arg) for arg in record.args)
            else:
                # With no arguments the message is the whole log line. With arguments
                # it is a format string, and redacting it could remove a placeholder.
                record.msg = _redact_log_value(record.msg)
        return True


# httpx logs the full URL of every request at INFO level.
logging.getLogger("httpx").addFilter(_RedactPresignedUrlLogFilter())


@contextmanager
def _redact_presigned_url() -> Iterator[None]:
    """Removes URL query strings from the httpx errors and log lines produced inside the
    block. The query string of a presigned URL has AWS credentials.

    Also trims the body of a failed response, which can repeat the query string.
    """
    token = _presigned_request_in_progress.set(True)
    try:
        yield
    except httpx.HTTPError as e:
        e.args = (_redact_query_strings(str(e)),)
        # The chained errors can also have the URL in their messages.
        e.__cause__ = None
        e.__context__ = None
        # `e.request` raises if httpx did not attach a request to the error.
        request = getattr(e, "_request", None)
        if request is not None:
            request.url = request.url.copy_with(query=b"redacted")
        if isinstance(e, httpx.HTTPStatusError):
            e.response._content = _trim_error_body(e.response.content)  # noqa: SLF001
            # httpx caches the decoded body the first time `text` is read.
            if hasattr(e.response, "_text"):
                del e.response._text  # noqa: SLF001
            # A redirect that was not followed has the URL in this header and in the
            # request that would follow it.
            if "Location" in e.response.headers:
                e.response.headers["Location"] = _redact_query_strings(
                    e.response.headers["Location"]
                )
            e.response.next_request = None
            # The responses of followed redirects have the URL and a Location header.
            e.response.history = []
        raise
    finally:
        _presigned_request_in_progress.reset(token)


@dataclass(frozen=True)
class S3Client:
    base_url: str
    headers: dict[str, str]

    def upload(self, key: str, deployment: str | None, f: BinaryIO) -> None:
        with httpx.Client() as client:
            # Step 1: Get presigned POST URL
            presigned_url_response = client.post(
                url=f"{self.base_url}/gen_artifact_post",
                headers=self.__add_deployment_header(deployment),
                json={"key": key},
            )
            presigned_url_response.raise_for_status()
            payload = presigned_url_response.json()

            # Step 2: Upload file to S3 via presigned POST
            upload_response = client.post(
                payload["url"],
                data=payload["fields"],
                files={"file": f},
            )
            upload_response.raise_for_status()

    def download(self, key: str, deployment: str | None) -> bytes:
        with httpx.Client() as client:
            # Step 1: Get presigned GET URL
            presigned_url_response = client.post(
                url=f"{self.base_url}/gen_artifact_get",
                headers=self.__add_deployment_header(deployment),
                json={"key": key},
            )
            presigned_url_response.raise_for_status()
            payload = presigned_url_response.json()

            # Step 2: Download file from S3
            with _redact_presigned_url():
                download_response = client.get(url=payload["url"])
                download_response.raise_for_status()

        return download_response.content

    def __add_deployment_header(self, deployment: str | None) -> dict[str, str]:
        return self.headers | ({"Dagster-Cloud-Deployment": deployment} if deployment else {})
