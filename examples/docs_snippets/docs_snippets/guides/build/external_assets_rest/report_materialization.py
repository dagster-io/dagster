import os

import requests


def report_materialization(base_url, asset_key, metadata, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        # Required for Dagster+, not needed for an open source webserver
        headers["Dagster-Cloud-Api-Token"] = token

    response = requests.post(
        f"{base_url}/report_asset_materialization/",
        json={"asset_key": asset_key, "metadata": metadata},
        headers=headers,
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


if __name__ == "__main__":
    # Run this as the last step of a job that runs outside Dagster, such as a cron
    # script that loads a partner's daily transaction file into your data lake.
    # Once the load succeeds, tell Dagster that `raw_transactions` was updated.
    rows_loaded = 1042  # In a real job, the row count from your load step

    report_materialization(
        # An open source webserver, or a Dagster+ deployment such as
        # https://my-org.dagster.cloud/prod
        base_url=os.environ.get("DAGSTER_URL", "http://localhost:3000"),
        asset_key="raw_transactions",
        metadata={"rows_loaded": rows_loaded},
        # Set only for Dagster+
        token=os.environ.get("DAGSTER_CLOUD_API_TOKEN"),
    )
