import socket
from collections.abc import Callable
from unittest import mock

import pytest
from dagster._utils import alert


@pytest.mark.parametrize("send", [alert.send_email_via_ssl, alert.send_email_via_starttls])
def test_mail_server_that_never_answers(send: Callable[..., None]) -> None:
    # The kernel accepts the connection, but nothing ever answers on it.
    with (
        socket.create_server(("127.0.0.1", 0)) as server,
        mock.patch.object(alert, "SMTP_TIMEOUT", 0.2),
        pytest.raises(OSError, match="timed out"),
    ):
        send(
            "from@example.com",
            "password",
            ["to@example.com"],
            "message",
            smtp_host="127.0.0.1",
            smtp_port=server.getsockname()[1],
            smtp_user="user",
        )
