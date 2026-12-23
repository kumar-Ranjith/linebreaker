"""Backtest the team models and save the predictions.

    python -m models.run_team_backtest --warehouse warehouse/linebreaker.duckdb --out r2

Prints, for totals and spreads, the mean absolute error of each model next
to the baseline and the line; for h2h, the Brier score and log loss next to
the baseline, the sportsbooks and the prediction markets, and a calibration
table. ``--chart`` also saves the calibration chart.
"""

import argparse
import logging
import os
from datetime import UTC, datetime

import duckdb
from dotenv import load_dotenv

from models import backtest, store, team

log = logging.getLogger("team_backtest")


def run(con, out_root, now, schema="", min_train_rows=200, block_days=14):
    """Returns {market: predictions}."""
    frame = team.load_frame(con, schema)
    results = {}
    for market_key in team.MARKETS:
        rows = team.scoreable(frame, market_key)
        predictions = team.walk_forward(
            rows, market_key, min_train_rows=min_train_rows, block_days=block_days
        )
        predictions = team.add_blend(predictions, market_key)
        results[market_key] = predictions
        log.info(
            "%s: %d games can be scored, %d predicted",
            market_key,
            len(rows),
            predictions["game_id"].nunique() if len(predictions) else 0,
        )
        if out_root and len(predictions):
            records = store.to_records(predictions, "backtest", market_key, now)
            store.write(con, records, store.run_path(out_root, "backtest", market_key, now))
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--warehouse", required=True, help="DuckDB warehouse file, or r2")
    parser.add_argument("--out", help="folder to save predictions under, or r2")
    parser.add_argument("--chart", help="path to save the calibration chart to")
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
    results = run(con, out, datetime.now(UTC), schema="gold.")

    show = {"index": False, "float_format": lambda value: f"{value:.3f}"}
    for market_key in ("totals", "spreads"):
        predictions = results[market_key]
        print(f"\n== {market_key}: mean absolute error ==")
        print(backtest.score(predictions).to_string(**show))
        print("-- model error minus baseline error, with a 95% range --")
        print(backtest.compare_to_baseline(predictions).to_string(**show))
        against_line = backtest.score_against_line(predictions)
        if len(against_line):
            print("-- on games with a sportsbook line --")
            print(against_line.to_string(**show))
    wins = results["h2h"]
    print("\n== h2h: chance the home team wins ==")
    print(team.score_probabilities(wins).to_string(**show))
    against_market = team.score_against_market(wins)
    if len(against_market):
        print("-- on games with a moneyline --")
        print(against_market.to_string(**show))
    table = team.calibration_table(wins)
    print("-- calibration --")
    print(table.to_string(**show))
    if args.chart and len(table):
        print("chart saved:", team.plot_calibration(table, args.chart))


if __name__ == "__main__":
    main()
