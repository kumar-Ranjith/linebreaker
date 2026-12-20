"""Builds the Spark session used by every Silver job.

The session has one Iceberg catalog named ``lake``. Tables are addressed as
``lake.silver.<table>``.

The catalog is a "Hadoop" catalog, which means the list of tables and each
table's history are plain files inside the warehouse folder. There is no
catalog server to run. That is safe here because only one job writes at a
time.

The warehouse folder is either:

- an R2 bucket, ``s3a://<bucket>/warehouse`` (the default, set from the R2_*
  environment variables), or
- a local folder, when ``LAKE_WAREHOUSE`` or the ``warehouse`` argument is a
  file path. Tests use this.
"""

import os

from pyspark.sql import SparkSession

ICEBERG_PACKAGE = "org.apache.iceberg:iceberg-spark-runtime-4.0_2.13:1.12.0"
# Lets Spark read and write s3a:// paths. Must match Spark's Hadoop version.
HADOOP_AWS_PACKAGE = "org.apache.hadoop:hadoop-aws:3.4.1"


def default_warehouse() -> str:
    if os.environ.get("LAKE_WAREHOUSE"):
        return os.environ["LAKE_WAREHOUSE"]
    return f"s3a://{os.environ['R2_BUCKET']}/warehouse"


def build_spark(warehouse: str | None = None, app_name: str = "linebreaker") -> SparkSession:
    warehouse = warehouse or default_warehouse()
    on_r2 = warehouse.startswith("s3a://")
    packages = [ICEBERG_PACKAGE] + ([HADOOP_AWS_PACKAGE] if on_r2 else [])

    builder = (
        SparkSession.builder.master("local[2]")
        .appName(app_name)
        # The data is small. Keep Spark small so it fits a free CI runner.
        .config("spark.driver.memory", "1g")
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.jars.packages", ",".join(packages))
        # Adds MERGE INTO and other Iceberg SQL to Spark.
        .config(
            "spark.sql.extensions",
            "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions",
        )
        .config("spark.sql.catalog.lake", "org.apache.iceberg.spark.SparkCatalog")
        .config("spark.sql.catalog.lake.type", "hadoop")
        .config("spark.sql.catalog.lake.warehouse", warehouse)
    )
    if on_r2:
        builder = (
            builder.config("spark.hadoop.fs.s3a.endpoint", os.environ["R2_ENDPOINT"])
            .config("spark.hadoop.fs.s3a.endpoint.region", "auto")
            .config("spark.hadoop.fs.s3a.access.key", os.environ["R2_ACCESS_KEY_ID"])
            .config("spark.hadoop.fs.s3a.secret.key", os.environ["R2_SECRET_ACCESS_KEY"])
            .config("spark.hadoop.fs.s3a.path.style.access", "true")
            .config(
                "spark.hadoop.fs.s3a.aws.credentials.provider",
                "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider",
            )
        )
    spark = builder.getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    return spark
