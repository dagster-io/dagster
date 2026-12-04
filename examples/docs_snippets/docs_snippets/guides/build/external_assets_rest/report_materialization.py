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
    # The last step of a job that runs outside Dagster, such as a cron script that
    # loads a partner's daily transaction file into your data lake. Once the load
    # succeeds, tell Dagster that the `raw_transactions` external asset was updated.
    rows_loaded = 1042

    # Dagster open source webserver
    report_materialization(
        "http://localhost:3000",
        "raw_transactions",
        {"rows_loaded": rows_loaded},
    )

    # Dagster+ deployment
    report_materialization(
        "https://my-org.dagster.cloud/prod",
        "raw_transactions",
        {"rows_loaded": rows_loaded},
        token=os.environ["DAGSTER_CLOUD_API_TOKEN"],
    )
