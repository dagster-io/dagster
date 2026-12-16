import os
import time

import pytest
import requests
from pyspark.sql import SparkSession

BIGQUERY_JARS = "com.google.cloud.spark:spark-bigquery-with-dependencies_2.12:0.28.0"
REQUIRED_GCP_ENV_VARS = [
    "GCP_PROJECT_ID",
    "GOOGLE_APPLICATION_CREDENTIALS",
]


def _missing_gcp_env_vars() -> list[str]:
    missing = [var for var in REQUIRED_GCP_ENV_VARS if not os.getenv(var)]
    creds_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    if creds_path and not os.path.exists(creds_path):
        missing.append("GOOGLE_APPLICATION_CREDENTIALS (file not found)")
    return missing


def pytest_runtest_setup(item):
    if "integration" not in item.keywords:
        return

    missing = _missing_gcp_env_vars()
    if missing:
        pytest.skip(f"Missing required GCP environment variables: {missing}")


@pytest.fixture(scope="module")
def gcs_jar_path(tmp_path_factory):
    # the shaded gcs connector jar is required to avoid dependency conflicts with the bigquery connector jar
    # however, the shaded jar cannot be automatically downloaded from the maven central repository when setting up
    # the spark session. So we download the jar ourselves
    jar_name = "gcs-connector-hadoop2-2.2.11-shaded.jar"
    jar_url = f"https://repo1.maven.org/maven2/com/google/cloud/bigdataoss/gcs-connector/hadoop2-2.2.11/{jar_name}"
    local_path = os.path.join(tmp_path_factory.mktemp("jars"), jar_name)

    max_retries = 3
    for attempt in range(max_retries):
        try:
            r = requests.get(jar_url, timeout=60)
            r.raise_for_status()
            with open(local_path, "wb+") as f:
                f.write(r.content)
            return local_path
        except (requests.RequestException, OSError):
            if attempt == max_retries - 1:
                raise
            time.sleep(2**attempt)

    return local_path  # unreachable, but satisfies type checker


@pytest.fixture(scope="module")
def spark(gcs_jar_path):
    spark = (
        SparkSession.builder.config(
            key="spark.jars.packages",
            value=BIGQUERY_JARS,
        )
        .config(key="spark.jars", value=gcs_jar_path)
        .getOrCreate()
    )

    # required config for the gcs connector. SparkContext._jsc is typed as
    # Optional[JavaObject] in pyspark stubs, but is guaranteed non-None after
    # SparkSession construction.
    spark._jsc.hadoopConfiguration().set(  # noqa: SLF001  # ty: ignore[missing-attribute, missing-union-attribute]
        "fs.gs.impl", "com.google.cloud.hadoop.fs.gcs.GoogleHadoopFileSystem"
    )
    spark._jsc.hadoopConfiguration().set(  # noqa: SLF001  # ty: ignore[missing-attribute, missing-union-attribute]
        "fs.gs.auth.service.account.enable", "true"
    )
    spark._jsc.hadoopConfiguration().set(  # noqa: SLF001  # ty: ignore[missing-attribute, missing-union-attribute]
        "google.cloud.auth.service.account.json.keyfile",
        os.getenv("GOOGLE_APPLICATION_CREDENTIALS"),
    )

    return spark
