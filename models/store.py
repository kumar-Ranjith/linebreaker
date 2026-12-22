"""Save predictions as append-only Parquet files.

Every run writes one new file and never changes an old one, so a saved
prediction cannot be edited after the fact. The warehouse can be rebuilt at
any time without losing a prediction, because it only reads these files.

    <root>/predictions/prediction_mode=backtest/market_key=player_points/run=20261222T001500Z.parquet

``root`` is a local folder or an ``s3://`` path.
"""

import hashlib
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pandas as pd

MODES = ("live", "backtest")
MODEL_VERSION = "v1"

COLUMNS = [
    "prediction_id",
    "prediction_mode",
    "market_key",
    "model_name",
    "model_version",
    "player_id",
    "game_id",
    "predicted_value",
    "predicted_at_ts",
    "train_end_date",
]


def prediction_id(mode: str, market_key: str, model: str, player_id: int, game_id: int) -> str:
    """The same prediction always gets the same id, whichever run made it."""
    text = f"{mode}|{market_key}|{model}|{MODEL_VERSION}|{player_id}|{game_id}"
    return hashlib.sha1(text.encode()).hexdigest()[:16]


def to_records(
    predictions: pd.DataFrame, mode: str, market_key: str, predicted_at: datetime
) -> pd.DataFrame:
    """Shape backtest or live predictions into the saved layout."""
    if mode not in MODES:
        raise ValueError(f"prediction_mode must be one of {MODES}")
    records = pd.DataFrame(
        {
            "prediction_mode": mode,
            "market_key": market_key,
            "model_name": predictions["model"],
            "model_version": MODEL_VERSION,
            "player_id": predictions["player_id"].astype("int64"),
            "game_id": predictions["game_id"].astype("int64"),
            "predicted_value": predictions["predicted_value"].astype(float),
            "predicted_at_ts": pd.Timestamp(predicted_at).tz_convert("UTC"),
            "train_end_date": predictions["train_end_date"],
        }
    )
    records["prediction_id"] = [
        prediction_id(mode, market_key, model, player, game)
        for model, player, game in zip(
            records["model_name"], records["player_id"], records["game_id"], strict=True
        )
    ]
    return records[COLUMNS]


def run_path(root: str, mode: str, market_key: str, predicted_at: datetime) -> str:
    stamp = predicted_at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    folder = f"{root.rstrip('/')}/predictions/prediction_mode={mode}/market_key={market_key}"
    return f"{folder}/run={stamp}.parquet"


def write(con: duckdb.DuckDBPyConnection, records: pd.DataFrame, path: str) -> str:
    """Write one new file. An existing file is never replaced."""
    # fetchall, not fetchone: the result must be read to the end before the
    # connection is used again.
    if con.execute("select file from glob(?)", [path]).fetchall():
        raise FileExistsError(f"{path} already exists; predictions are append-only")
    if "://" not in path:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    con.register("records_to_write", records)
    try:
        con.execute(f"copy (select * from records_to_write) to '{path}' (format parquet)")
    finally:
        con.unregister("records_to_write")
    return path
