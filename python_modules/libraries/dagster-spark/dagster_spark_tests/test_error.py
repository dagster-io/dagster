import os
import uuid

from dagster._utils import file_relative_path
from dagster._utils.test import wrap_op_in_graph_and_execute
from dagster_shared.yaml_utils import safe_load_yaml
from dagster_spark import spark_resource
from dagster_spark.ops import create_spark_op

CONFIG_FILE = """
ops:
  spark_op:
    config:
      spark_home: /your/spark_home
      application_jar: "{path}"
      deploy_mode: "client"
      application_arguments: "--local-path /tmp/dagster/events/data --date 2019-01-01"
      master_url: "local[*]"
      spark_conf:
        spark:
          app:
            name: "test_app"
"""

RESOURCE_DEFS = {"spark": spark_resource}


def test_jar_not_found():
    spark_op = create_spark_op("spark_op", main_class="something")
    # guid guaranteed to not exist
    run_config = safe_load_yaml(CONFIG_FILE.format(path=str(uuid.uuid4())))

    result = wrap_op_in_graph_and_execute(
        spark_op, run_config=run_config, raise_on_error=False, resources=RESOURCE_DEFS
    )
    assert result.is_node_failed("spark_op")
    assert (
        "does not exist. A valid jar must be built before running this op."
        in result.failure_data_for_node("spark_op").error.cause.message  # ty: ignore[missing-attribute, missing-union-attribute]
    )


NO_SPARK_HOME_CONFIG_FILE = """
ops:
  spark_op:
    config:
      application_jar: "{path}"
      deploy_mode: "client"
      application_arguments: "--local-path /tmp/dagster/events/data --date 2019-01-01"
      master_url: "local[*]"
      spark_conf:
        spark:
          app:
            name: "test_app"
"""


def test_no_spark_home():
    if "SPARK_HOME" in os.environ:
        del os.environ["SPARK_HOME"]

    spark_op = create_spark_op("spark_op", main_class="something")
    run_config = safe_load_yaml(
        NO_SPARK_HOME_CONFIG_FILE.format(path=file_relative_path(__file__, "."))
    )

    result = wrap_op_in_graph_and_execute(
        spark_op, run_config=run_config, raise_on_error=False, resources=RESOURCE_DEFS
    )
    assert result.is_node_failed("spark_op")
    assert (
        "No spark home set. You must either pass spark_home in config or set "
        "$SPARK_HOME in your environment (got None)."
        in result.failure_data_for_node("spark_op").error.cause.message  # ty: ignore[missing-attribute, missing-union-attribute]
    )


def test_command_injection_repro_is_neutralized(tmp_path):
    marker = tmp_path / "dagster_injection_marker.txt"
    payload = f"realarg ; id > {marker} ; echo INJECTED_MARKER"

    spark_op = create_spark_op("spark_op", main_class="org.example.Main")
    run_config = {
        "ops": {
            "spark_op": {
                "config": {
                    "master_url": "local[*]",
                    # A real file so we get past the jar-existence check and reach execution.
                    "application_jar": file_relative_path(__file__, "fake.jar"),
                    # A path with no spark-submit binary, mirroring the original repro.
                    "spark_home": str(tmp_path / "nonexistent_spark"),
                    "application_arguments": payload,
                }
            }
        }
    }
    result = wrap_op_in_graph_and_execute(
        spark_op, run_config=run_config, raise_on_error=False, resources=RESOURCE_DEFS
    )

    # The injected command must never run.
    assert not marker.exists()
    # The absent spark-submit must be reported as a failure, not masked as SUCCESS.
    assert result.is_node_failed("spark_op")
