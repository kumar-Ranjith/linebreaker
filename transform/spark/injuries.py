"""Silver job: raw balldontlie injury snapshots to ``lake.silver.injury_snapshot``.

One row per player per snapshot. A snapshot is the whole injury report as it
stood at one moment, saved by the lines job shortly before games tip off.

The snapshot time is part of the key, so a later report never overwrites an
earlier one. That matters for honest predictions: a model may only use a
report taken before the game it predicts.

The pull time is not inside the response, so it is read from the file path:
``injuries/date=2026-12-20/injuries_195834Z_p001.json.gz`` was pulled at
2026-12-20 19:58:34 UTC.

Run it:

    python -m transform.spark.injuries --raw ../linebreaker-data/raw/bdl
    python -m transform.spark.injuries --raw raw/bdl --days-back 5
"""

import argparse
import logging
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

from transform.spark.odds_lines import upsert
from transform.spark.session import build_spark

TABLE = "lake.silver.injury_snapshot"
KEY = ["player_id", "snapshot_ts"]

log = logging.getLogger("silver.injuries")

_PLAYER = T.StructType(
    [
        T.StructField("id", T.LongType()),
        T.StructField("first_name", T.StringType()),
        T.StructField("last_name", T.StringType()),
        T.StructField("team_id", T.LongType()),
    ]
)
_ROW = T.StructType(
    [
        T.StructField("player", _PLAYER),
        T.StructField("status", T.StringType()),
        T.StructField("return_date", T.StringType()),
        T.StructField("description", T.StringType()),
    ]
)
RAW_SCHEMA = T.StructType([T.StructField("data", T.ArrayType(_ROW))])

CREATE_TABLE = f"""
CREATE TABLE IF NOT EXISTS {TABLE} (
    player_id BIGINT NOT NULL,
    snapshot_ts TIMESTAMP NOT NULL,
    status STRING,
    is_out BOOLEAN,
    return_date DATE,
    return_date_raw STRING,
    description STRING,
    team_id BIGINT,
    player_first_name STRING,
    player_last_name STRING,
    loaded_at TIMESTAMP
) USING iceberg
"""


def raw_files(raw_root: Path, since: date | None = None) -> list[Path]:
    """Injury files under every ``date=`` folder, optionally from a date on."""
    files = []
    for folder in sorted((raw_root / "injuries").glob("date=*")):
        try:
            pull_date = date.fromisoformat(folder.name.split("=")[1])
        except ValueError:
            log.warning("skipping folder with an unreadable date: %s", folder.name)
            continue
        if since is None or pull_date >= since:
            files.extend(sorted(folder.glob("injuries_*.json.gz")))
    return files


def read_raw(spark: SparkSession, files: list[Path]) -> DataFrame:
    raw = spark.read.schema(RAW_SCHEMA).option("multiLine", "true").json([str(f) for f in files])
    # _metadata.file_path is deterministic, which MERGE needs because the
    # snapshot time taken from it is part of the match condition.
    return raw.select("data", F.col("_metadata.file_path").alias("source_file"))


def snapshot_from_path(path):
    """The pull time, from ``.../date=2026-12-20/injuries_195834Z_p001.json.gz``.
    Null if the path does not have that shape."""
    day = F.regexp_extract(path, r"date=(\d{4}-\d{2}-\d{2})/", 1)
    clock = F.regexp_extract(path, r"injuries_(\d{6})Z_p\d+\.json\.gz$", 1)
    return F.try_to_timestamp(F.concat(day, F.lit(" "), clock), F.lit("yyyy-MM-dd HHmmss"))


def transform(raw: DataFrame, loaded_at: datetime) -> DataFrame:
    rows = raw.select("source_file", F.posexplode("data").alias("position", "r"))
    shaped = rows.select(
        F.col("r.player.id").alias("player_id"),
        snapshot_from_path(F.col("source_file")).alias("snapshot_ts"),
        F.col("r.status").alias("status"),
        # Only "Out" is certain. Doubtful, Questionable and the rest are not.
        F.coalesce(F.lower(F.trim("r.status")) == "out", F.lit(False)).alias("is_out"),
        F.substring("r.return_date", 1, 10).try_cast("date").alias("return_date"),
        F.col("r.return_date").alias("return_date_raw"),
        F.col("r.description").alias("description"),
        F.col("r.player.team_id").alias("team_id"),
        F.col("r.player.first_name").alias("player_first_name"),
        F.col("r.player.last_name").alias("player_last_name"),
        F.lit(loaded_at).cast("timestamp").alias("loaded_at"),
        "source_file",
        "position",
    ).dropna(subset=KEY)
    # A player listed twice in one snapshot: keep the first listing.
    in_order = Window.partitionBy(*KEY).orderBy("source_file", "position")
    return (
        shaped.withColumn("_rank", F.row_number().over(in_order))
        .where("_rank = 1")
        .drop("_rank", "source_file", "position")
    )


def run(spark: SparkSession, raw_root: Path, since: date | None = None) -> int:
    """Load raw snapshots into the table. Returns the table's row count."""
    spark.sql("CREATE NAMESPACE IF NOT EXISTS lake.silver")
    spark.sql(CREATE_TABLE)
    files = raw_files(raw_root, since)
    if files:
        loaded_at = datetime.now(UTC).replace(tzinfo=None)
        upsert(spark, TABLE, KEY, transform(read_raw(spark, files), loaded_at))
        log.info("merged %d injury files", len(files))
    else:
        log.info("no injury files to load")
    return spark.table(TABLE).count()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--raw", type=Path, required=True, help="raw balldontlie folder")
    parser.add_argument("--days-back", type=int, help="only load pull dates this recent")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    since = date.today() - timedelta(days=args.days_back) if args.days_back else None

    spark = build_spark(app_name="silver_injuries")
    try:
        log.info("%s now has %d rows", TABLE, run(spark, args.raw, since))
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
