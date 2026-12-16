from dagster_iceberg.config import IcebergCatalogConfig  # ty: ignore[import-not-found]
from dagster_iceberg.io_manager.arrow import PyArrowIcebergIOManager  # ty: ignore[import-not-found]

io_manager = PyArrowIcebergIOManager(
    name="test",
    config=IcebergCatalogConfig(
        properties={
            "uri": "postgresql+psycopg2://test:test@localhost:5432/test",
            "warehouse": "file:///path/to/warehouse",
        }
    ),
    namespace="dagster",
)
