import pytest
from dagster_hightouch.utils import parse_sync_run_details


@pytest.mark.parametrize(
    ("finished_at", "expected"),
    [
        ("2024-01-01T00:05:00.500Z", 300),
        ("2024-01-02T01:00:00.000Z", 25 * 60 * 60),
    ],
)
def test_parse_sync_run_details_elapsed_seconds(finished_at, expected):
    parsed = parse_sync_run_details(
        {
            "startedAt": "2024-01-01T00:00:00.000Z",
            "finishedAt": finished_at,
            "plannedRows": {},
            "successfulRows": {},
            "failedRows": {},
        }
    )
    assert parsed.elapsed_seconds == expected
