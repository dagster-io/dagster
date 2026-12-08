import json
from unittest import mock

import requests

from docs_snippets.guides.build.external_assets_rest.report_materialization import (
    report_materialization,
)


def _capture_request(token=None):
    # Patch where requests sends the prepared request, not your function, so
    # the test sees the request exactly as it would leave your machine.
    ok = mock.Mock(spec=requests.Response, status_code=200)
    ok.json.return_value = {}

    with mock.patch("requests.Session.send", return_value=ok) as send:
        report_materialization(
            "http://localhost:3000", "raw_transactions", {"rows": 10}, token=token
        )

    send.assert_called_once()
    return send.call_args.args[0]  # The requests.PreparedRequest that was sent


def test_sends_materialization_request():
    request = _capture_request()

    assert request.method == "POST"
    assert request.url.endswith("/report_asset_materialization/")
    body = json.loads(request.body)
    assert body["asset_key"] == "raw_transactions"
    assert body["metadata"] == {"rows": 10}
    assert "Dagster-Cloud-Api-Token" not in request.headers


def test_sends_token_for_dagster_plus():
    request = _capture_request(token="YOUR_USER_TOKEN")

    assert request.headers["Dagster-Cloud-Api-Token"] == "YOUR_USER_TOKEN"
