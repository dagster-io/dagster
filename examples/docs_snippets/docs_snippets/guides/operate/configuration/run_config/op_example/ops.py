# pyright: reportMissingImports=false

# start
import dagster as dg

from .resources import MyOpConfig  # ty: ignore[import-not-found]


@dg.op
def print_greeting(config: MyOpConfig):
    print(f"hello {config.person_name}")  # noqa: T201


# end
