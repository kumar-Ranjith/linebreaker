"""Shared test fixtures."""

import pytest


@pytest.fixture(scope="session")
def spark(tmp_path_factory):
    """One local Spark session for the whole test run, with an Iceberg
    warehouse in a temporary folder. Starting Spark is slow, so tests share it."""
    pytest.importorskip("pyspark")
    from transform.spark.session import build_spark

    session = build_spark(warehouse=str(tmp_path_factory.mktemp("warehouse")))
    yield session
    session.stop()
