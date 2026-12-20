"""Tests for the Silver injury_snapshot table, on a local Iceberg warehouse."""

from datetime import date

import pytest

pytest.importorskip("pyspark")

from pyspark.sql import functions as F  # noqa: E402

from tests.silver_builders import columns_of, write_gz  # noqa: E402
from transform.spark.injuries import TABLE, raw_files, run, snapshot_from_path  # noqa: E402

pytestmark = pytest.mark.spark

EXPECTED_COLUMNS = [
    ("player_id", "bigint"),
    ("snapshot_ts", "timestamp"),
    ("status", "string"),
    ("is_out", "boolean"),
    ("return_date", "date"),
    ("return_date_raw", "string"),
    ("description", "string"),
    ("team_id", "bigint"),
    ("player_first_name", "string"),
    ("player_last_name", "string"),
    ("loaded_at", "timestamp"),
]


def injury(player_id, status="Out", return_date="2026-12-22", description="Knee", **player):
    details = {"id": player_id, "first_name": "A", "last_name": "B", "team_id": 2, **player}
    return {
        "player": details,
        "status": status,
        "return_date": return_date,
        "description": description,
    }


def write_snapshot(raw_root, rows, day="2026-12-20", stamp="195834Z", page=1):
    path = raw_root / "injuries" / f"date={day}" / f"injuries_{stamp}_p{page:03d}.json.gz"
    write_gz(path, {"data": rows, "meta": {}} if isinstance(rows, list) else rows)


@pytest.fixture
def raw_root(tmp_path, spark):
    spark.sql(f"DROP TABLE IF EXISTS {TABLE}")
    return tmp_path


def by_player(spark):
    return {row["player_id"]: row for row in spark.table(TABLE).collect()}


def test_one_row_per_player_per_snapshot(spark, raw_root):
    write_snapshot(raw_root, [injury(1), injury(2, status="Questionable")])

    assert run(spark, raw_root) == 2
    row = by_player(spark)[2]
    assert (row["status"], row["is_out"], row["team_id"]) == ("Questionable", False, 2)
    assert (row["return_date"], row["description"]) == (date(2026, 12, 22), "Knee")


def test_snapshot_time_comes_from_the_file_name(spark, raw_root):
    write_snapshot(raw_root, [injury(1)], day="2026-12-20", stamp="195834Z")
    run(spark, raw_root)

    times = spark.sql(
        f"SELECT date_format(snapshot_ts, 'yyyy-MM-dd HH:mm:ss') AS t FROM {TABLE}"
    ).collect()
    assert [row["t"] for row in times] == ["2026-12-20 19:58:34"]


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/raw/bdl/injuries/date=2026-12-20/injuries_195834Z_p001.json.gz", "2026-12-20 19:58:34"),
        ("/raw/bdl/injuries/date=2026-12-20/injuries_000000Z_p012.json.gz", "2026-12-20 00:00:00"),
        ("/raw/bdl/injuries/date=2026-12-20/injuries_256199Z_p001.json.gz", None),
        ("/raw/bdl/injuries/date=2026-12-20/injuries_p001.json.gz", None),
        ("/raw/bdl/injuries/injuries_195834Z_p001.json.gz", None),
    ],
)
def test_snapshot_time_is_null_for_a_path_of_the_wrong_shape(spark, path, expected):
    column = F.date_format(snapshot_from_path(F.lit(path)), "yyyy-MM-dd HH:mm:ss")

    assert spark.range(1).select(column.alias("t")).collect()[0]["t"] == expected


def test_later_snapshot_is_added_and_the_earlier_one_is_kept(spark, raw_root):
    write_snapshot(raw_root, [injury(1, status="Questionable")], stamp="195834Z")
    write_snapshot(raw_root, [injury(1, status="Out")], stamp="233710Z")

    assert run(spark, raw_root) == 2
    statuses = spark.sql(f"SELECT status FROM {TABLE} ORDER BY snapshot_ts").collect()
    assert [row["status"] for row in statuses] == ["Questionable", "Out"]


def test_pages_of_one_snapshot_load_together(spark, raw_root):
    write_snapshot(raw_root, [injury(1), injury(2)], page=1)
    write_snapshot(raw_root, [injury(3)], page=2)

    assert run(spark, raw_root) == 3
    assert spark.table(TABLE).select("snapshot_ts").distinct().count() == 1


def test_player_listed_twice_in_a_snapshot_keeps_the_first_listing(spark, raw_root):
    write_snapshot(raw_root, [injury(1, status="Out"), injury(1, status="Probable")], page=1)
    write_snapshot(raw_root, [injury(1, status="Doubtful")], page=2)

    assert run(spark, raw_root) == 1
    assert by_player(spark)[1]["status"] == "Out"


@pytest.mark.parametrize(
    ("status", "is_out"),
    [
        ("Out", True),
        ("out", True),
        (" Out ", True),
        ("Out For Season", False),  # only the plain status counts
        ("Doubtful", False),
        ("Questionable", False),
        ("Day-To-Day", False),
        ("Probable", False),
        ("Available", False),
        ("", False),
        (None, False),
    ],
)
def test_only_a_plain_out_status_is_out(spark, raw_root, status, is_out):
    write_snapshot(raw_root, [injury(1, status=status)])
    run(spark, raw_root)

    row = by_player(spark)[1]
    assert row["is_out"] is is_out
    assert row["status"] == status  # the original text is kept


@pytest.mark.parametrize(
    ("sent", "expected"),
    [
        ("2026-12-22", date(2026, 12, 22)),
        ("2027-07-01", date(2027, 7, 1)),  # out for the season
        ("2026-12-22T00:00:00Z", date(2026, 12, 22)),
        ("Dec 22", None),
        ("2026-02-30", None),
        ("", None),
        (None, None),
    ],
)
def test_return_date_is_read_or_null_and_the_text_is_kept(spark, raw_root, sent, expected):
    write_snapshot(raw_root, [injury(1, return_date=sent)])
    run(spark, raw_root)

    row = by_player(spark)[1]
    assert (row["return_date"], row["return_date_raw"]) == (expected, sent)


def test_rows_without_a_player_id_are_dropped(spark, raw_root):
    rows = [injury(1), injury(None), {"status": "Out"}, {"player": None, "status": "Out"}]
    write_snapshot(raw_root, rows)

    assert run(spark, raw_root) == 1


def test_missing_details_are_null_and_long_text_is_kept_whole(spark, raw_root):
    long_text = "Injury/Illness - Head; contusion. " * 40
    write_snapshot(raw_root, [{"player": {"id": 1}}, injury(2, description=long_text)])
    run(spark, raw_root)

    rows = by_player(spark)
    assert (rows[1]["status"], rows[1]["is_out"], rows[1]["team_id"]) == (None, False, None)
    assert rows[2]["description"] == long_text


def test_names_are_saved_exactly_as_sent(spark, raw_root):
    write_snapshot(raw_root, [injury(1, first_name="Luka", last_name="Dončić")])
    run(spark, raw_root)

    assert by_player(spark)[1]["player_last_name"] == "Dončić"


@pytest.mark.parametrize("body", [{"data": []}, {"data": None}, {"error": "Unauthorized"}])
def test_snapshot_without_rows_loads_nothing(spark, raw_root, body):
    write_snapshot(raw_root, body)

    assert run(spark, raw_root) == 0


def test_no_raw_folder_gives_an_empty_table_with_the_expected_columns(spark, raw_root):
    assert run(spark, raw_root) == 0
    assert columns_of(spark.table(TABLE)) == EXPECTED_COLUMNS
    nullable = {field.name: field.nullable for field in spark.table(TABLE).schema.fields}
    assert (nullable["player_id"], nullable["snapshot_ts"]) == (False, False)


def test_rerun_adds_no_rows_and_keys_stay_unique(spark, raw_root):
    write_snapshot(raw_root, [injury(1), injury(2)], stamp="195834Z")
    write_snapshot(raw_root, [injury(1)], day="2026-12-21", stamp="003710Z")

    assert run(spark, raw_root) == run(spark, raw_root) == 3
    table = spark.table(TABLE)
    assert table.count() == table.select("player_id", "snapshot_ts").distinct().count()


def test_files_are_picked_by_date_and_odd_folders_are_skipped(tmp_path):
    write_snapshot(tmp_path, [injury(1)], day="2026-12-19", stamp="210000Z")
    write_snapshot(tmp_path, [injury(1)], day="2026-12-20", stamp="195834Z")
    write_snapshot(tmp_path, [injury(1)], day="someday", stamp="195834Z")

    assert len(raw_files(tmp_path)) == 2
    recent = raw_files(tmp_path, since=date(2026, 12, 20))
    assert [f.parent.name for f in recent] == ["date=2026-12-20"]
    assert raw_files(tmp_path / "missing") == []
