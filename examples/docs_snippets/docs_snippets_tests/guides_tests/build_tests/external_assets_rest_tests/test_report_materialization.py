from unittest import mock

import pytest
import requests

from docs_snippets.guides.build.external_assets_rest.report_materialization import (
    report_materialization,
)


def _response(status_code: int, body: dict) -> requests.Response:
    response = requests.Response()
    response.status_code = status_code
    response._content = requests.models.complexjson.dumps(body).encode()  # noqa: SLF001
    return response


def test_report_materialization_oss_sends_no_token() -> None:
    with mock.patch("requests.post", return_value=_response(200, {})) as post:
        result = report_materialization(
            "http://localhost:3000", "example_asset", {"rows": 10}
        )

    assert result == {}
    post.assert_called_once_with(
        "http://localhost:3000/report_asset_materialization/",
        json={"asset_key": "example_asset", "metadata": {"rows": 10}},
        headers={"Content-Type": "application/json"},
        timeout=30,
    )


def test_report_materialization_dagster_plus_sends_token() -> None:
    with mock.patch("requests.post", return_value=_response(200, {})) as post:
        report_materialization(
            "https://my-org.dagster.cloud/prod",
            "example_asset",
            {"rows": 10},
            token="YOUR_USER_TOKEN",
        )

    assert (
        post.call_args.args[0]
        == "https://my-org.dagster.cloud/prod/report_asset_materialization/"
    )
    assert post.call_args.kwargs["headers"] == {
        "Content-Type": "application/json",
        "Dagster-Cloud-Api-Token": "YOUR_USER_TOKEN",
    }


def test_report_materialization_raises_on_bad_request() -> None:
    bad = _response(400, {"error": "Empty asset key"})
    with mock.patch("requests.post", return_value=bad):
        with pytest.raises(requests.HTTPError):
            report_materialization("http://localhost:3000", "example_asset", {})
