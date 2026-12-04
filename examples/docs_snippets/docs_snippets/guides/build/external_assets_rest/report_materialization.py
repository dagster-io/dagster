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
    # Open source webserver running locally
    report_materialization("http://localhost:3000", "example_asset", {"rows": 10})

    # Dagster+ deployment
    report_materialization(
        "https://my-org.dagster.cloud/prod",
        "example_asset",
        {"rows": 10},
        token="YOUR_USER_TOKEN",
    )
