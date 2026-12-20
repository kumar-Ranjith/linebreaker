"""Builders for made-up balldontlie rows, shared by the Silver edge case tests.

Every builder returns a normal, valid row. A test changes only the field it is
about, so it is clear which value caused the result.
"""

import gzip
import json

from pyspark.sql import functions as F

GAME = {
    "id": 900,
    "date": "2026-12-18",
    "season": 2026,
    "postseason": False,
    "home_team_id": 4,
    "visitor_team_id": 21,
}


def stat_row(stat_id, player_id, team_id=4, minutes="20:00", **overrides):
    """One player's line in one game, as the stats endpoint sends it."""
    row = {
        "id": stat_id,
        "min": minutes,
        "fgm": 4, "fga": 9, "fg3m": 1, "fg3a": 3, "ftm": 1, "fta": 2,
        "oreb": 1, "dreb": 4, "reb": 5, "ast": 3, "stl": 1, "blk": 0,
        "turnover": 2, "pf": 2, "pts": 10, "plus_minus": 5,
        "player": {"id": player_id, "first_name": "A", "last_name": "B", "position": "G"},
        "team": {"id": team_id},
        "game": GAME,
    }  # fmt: skip
    row.update(overrides)
    return row


def team(team_id, abbreviation, **overrides):
    row = {
        "id": team_id,
        "abbreviation": abbreviation,
        "city": "City",
        "name": "Name",
        "full_name": f"City {abbreviation}",
        "conference": "East",
        "division": "Atlantic",
    }
    row.update(overrides)
    return row


BOS, NYK, LAL = team(2, "BOS"), team(20, "NYK"), team(14, "LAL")


def game_row(game_id, home=BOS, visitor=NYK, **overrides):
    """One finished game, as the games endpoint sends it."""
    row = {
        "id": game_id,
        "date": "2026-12-18",
        "datetime": "2026-12-19T00:30:00.000Z",
        "season": 2026,
        "status": "Final",
        "period": 4,
        "postseason": False,
        "postponed": False,
        "home_team_score": 110,
        "visitor_team_score": 104,
        "home_team": home,
        "visitor_team": visitor,
    }
    row.update(overrides)
    return row


def parse(spark, schema, body):
    """Read one response body with the job's own schema, without any files."""
    raw = spark.createDataFrame([(json.dumps(body),)], ["value"])
    return raw.select(F.from_json("value", schema).alias("j")).select("j.*")


def write_gz(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write(body if isinstance(body, str) else json.dumps(body))


def date_folder(raw_root, day, success=True):
    folder = raw_root / "stats" / f"game_date={day}"
    folder.mkdir(parents=True, exist_ok=True)
    if success:
        (folder / "_SUCCESS").write_text("{}")
    return folder


def columns_of(frame):
    """(name, type) for every column, in order."""
    return [(field.name, field.dataType.simpleString()) for field in frame.schema.fields]
