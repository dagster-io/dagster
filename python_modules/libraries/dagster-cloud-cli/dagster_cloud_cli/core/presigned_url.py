import logging
import re
from collections.abc import Mapping
from contextvars import ContextVar
from typing import Any, Literal

import requests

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


_log_filter = _RedactPresignedUrlLogFilter()


def _add_log_filter_to_urllib3_loggers() -> None:
    """urllib3 logs the path and query string of a request when it retries the request,
    and at DEBUG level for every request. A filter applies only to the logger it is added
    to, so add it to each urllib3 logger.
    """
    for logger_name, logger in list(logging.root.manager.loggerDict.items()):
        if logger_name.startswith("urllib3") and isinstance(logger, logging.Logger):
            # addFilter does nothing if the logger already has the filter
            logger.addFilter(_log_filter)


class PresignedUrl:
    """A presigned S3 URL received from the Dagster+ API.

    The query string of a presigned URL has AWS credentials. Wrap the URL in this class
    when parsing the API response, and send requests only with `request`.

    This class keeps the query string out of what a user can see:
    - the string form of this object
    - the errors that `requests` raises
    - the log lines that urllib3 writes
    - the URL and body of the returned response
    """

    def __init__(self, url: str):
        self._url = url

    def __str__(self) -> str:
        return _redact_query_strings(self._url)

    def __repr__(self) -> str:
        return f"PresignedUrl({str(self)!r})"

    def request(
        self,
        method: Literal["GET", "PUT", "HEAD", "DELETE"],
        session: requests.Session | None = None,
        **kwargs: Any,
    ) -> requests.Response:
        """Sends the request with `requests`, or with `session` to use its retry settings."""
        if kwargs.get("stream") or (session is not None and session.stream is True):
            # A streamed body is read after this method returns, so errors and log
            # lines from reading it would not be redacted.
            raise ValueError("PresignedUrl.request does not support stream=True")
        # Called on each request to cover urllib3 loggers created since the last one.
        _add_log_filter_to_urllib3_loggers()
        token = _presigned_request_in_progress.set(True)
        try:
            response = getattr(session or requests, method.lower())(self._url, **kwargs)
        except requests.RequestException as e:
            e.args = (_redact_query_strings(str(e)),)
            # The chained errors also have the URL in their messages.
            e.__cause__ = None
            e.__context__ = None
            if e.request is not None:
                e.request.url = str(self)
            if e.response is not None:
                self._redact_response(e.response)
            raise
        finally:
            _presigned_request_in_progress.reset(token)

        self._redact_response(response)
        return response

    def _redact_response(self, response: requests.Response) -> None:
        """Removes the URL from each place that `response` keeps it."""
        # `raise_for_status` writes this URL into its error message.
        response.url = str(self)
        if response.request is not None:
            response.request.url = str(self)
        # The responses of followed redirects have the URL and a Location header.
        response.history = []
        # A redirect that was not followed has the URL in this header and in the request
        # that would follow it.
        if "Location" in response.headers:
            response.headers["Location"] = _redact_query_strings(response.headers["Location"])
        response._next = None  # noqa: SLF001  # ty: ignore[unresolved-attribute]
        if not response.ok:
            response._content = _trim_error_body(response.content)  # noqa: SLF001
        # The urllib3 response has the URL, the original headers and the retry history.
        # The body is already read, because `request` rejects `stream=True`.
        response.raw = None
