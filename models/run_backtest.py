"""Backtest the player models against the baseline and save the predictions.

    python -m models.run_backtest --warehouse warehouse/linebreaker.duckdb

Reads the feature table from a local copy of the warehouse file, walks
forward through the games in blocks, prints the mean absolute error of each
model next to the baseline, and writes every prediction to ``--out`` with
``prediction_mode = backtest``.
"""

import argparse
import logging
from datetime import UTC, datetime

import duckdb

from models import backtest, dataset, store

log = logging.getLogger("backtest")


def run(
    con: duckdb.DuckDBPyConnection,
    market_key: str,
    out_root: str | None,
    now: datetime,
    schema: str = "",
    min_train_rows: int = 2000,
    block_days: int = 14,
):
    """Returns (predictions, overall scores, scores by season, scores
    against the sportsbook line)."""
    frame = dataset.load_frame(con, market_key, schema)
    rows = dataset.scoreable(frame, market_key)
    log.info("%s: %d rows can be scored, of %d in the table", market_key, len(rows), len(frame))

    predictions = backtest.walk_forward(
        rows,
        dataset.FEATURES,
        dataset.baseline_column(market_key),
        min_train_rows=min_train_rows,
        block_days=block_days,
    )
    overall = backtest.score(predictions)
    by_season = backtest.score(predictions, by=["season"])
    against_line = backtest.score_against_line(predictions)
    if out_root and len(predictions):
        records = store.to_records(predictions, "backtest", market_key, now)
        path = store.write(con, records, store.run_path(out_root, "backtest", market_key, now))
        log.info("saved %d predictions to %s", len(records), path.split("/predictions/")[-1])
    return predictions, overall, by_season, against_line


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--warehouse", required=True, help="path of the DuckDB warehouse file")
    parser.add_argument(
        "--market", default="all", choices=["all", *dataset.MARKETS], help="one market, or all"
    )
    parser.add_argument("--out", help="folder (or s3:// path) to save predictions under")
    parser.add_argument("--block-days", type=int, default=14)
    parser.add_argument("--min-train-rows", type=int, default=2000)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    con = duckdb.connect()
    con.execute(f"attach '{args.warehouse}' as gold (read_only)")
    now = datetime.now(UTC)
    show = {"index": False, "float_format": lambda value: f"{value:.3f}"}
    for market in dataset.MARKETS if args.market == "all" else [args.market]:
        _, overall, by_season, against_line = run(
            con,
            market,
            args.out,
            now,
            schema="gold.",
            min_train_rows=args.min_train_rows,
            block_days=args.block_days,
        )
        print(f"\n== {market}: mean absolute error ==")
        print(overall.to_string(**show))
        print(by_season.to_string(**show))
        if len(against_line):
            print(f"-- {market}: on games with a sportsbook line --")
            print(against_line.to_string(**show))


if __name__ == "__main__":
    main()
