import dagster as dg
from dagster_dbt import DbtProjectComponent

@dg.component_instance
def load(context: dg.ComponentLoadContext) -> DbtProjectComponent: ...  # ty: ignore[invalid-implicit-return-in-function-with-stub-body]
