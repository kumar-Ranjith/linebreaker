"""Backtest the player models against the baseline and save the predictions.

    python -m models.run_backtest --warehouse warehouse/linebreaker.duckdb --out warehouse
    python -m models.run_backtest --warehouse r2 --out r2

``r2`` means the private bucket: the nightly warehouse file is read from
there and the predictions are saved there, using the settings in ``.env``.

Reads the feature table from a local copy of the warehouse file, walks
forward through the games in blocks, prints the mean absolute error of each
model next to the baseline, and writes every prediction to ``--out`` with
``prediction_mode = backtest``.
"""

import argparse
import logging
import os
from datetime import UTC, datetime

import duckdb
from dotenv import load_dotenv

from models import backtest, blend, dataset, store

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
        references={backtest.MEDIAN_BASELINE: dataset.median_baseline_column(market_key)},
        min_train_rows=min_train_rows,
        block_days=block_days,
    )
    # Two blends of the forecasts above, weighted by how each did on earlier
    # games: one aimed at the typical game, one at the average (for combos).
    predictions = blend.add_blend(predictions)
    predictions = blend.add_blend(predictions, blend.BLEND_MEAN, blend.MEAN_MEMBERS, "squared")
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
    parser.add_argument("--warehouse", required=True, help="DuckDB warehouse file, or r2")
    parser.add_argument(
        "--market", default="all", choices=["all", *dataset.MARKETS], help="one market, or all"
    )
    parser.add_argument("--out", help="folder to save predictions under, or r2")
    parser.add_argument("--block-days", type=int, default=14)
    parser.add_argument("--min-train-rows", type=int, default=2000)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    con = duckdb.connect()
    warehouse, out = args.warehouse, args.out
    if "r2" in (warehouse, out):
        root = store.connect_r2(con, dict(os.environ))
        warehouse = f"{root}/gold/linebreaker.duckdb" if warehouse == "r2" else warehouse
        out = root if out == "r2" else out
    con.execute(f"attach '{warehouse}' as gold (read_only)")
    now = datetime.now(UTC)
    show = {"index": False, "float_format": lambda value: f"{value:.3f}"}
    for market in dataset.MARKETS if args.market == "all" else [args.market]:
        predictions, overall, by_season, against_line = run(
            con,
            market,
            out,
            now,
            schema="gold.",
            min_train_rows=args.min_train_rows,
            block_days=args.block_days,
        )
        print(f"\n== {market}: mean absolute error ==")
        print(overall.to_string(**show))
        print(by_season.to_string(**show))
        print(f"-- {market}: model error minus baseline error, with a 95% range --")
        print(backtest.compare_to_baseline(predictions).to_string(**show))
        if len(against_line):
            print(f"-- {market}: on games with a sportsbook line --")
            print(against_line.to_string(**show))


if __name__ == "__main__":
    main()
