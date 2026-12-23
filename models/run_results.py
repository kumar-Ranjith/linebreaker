"""Write the results report from a warehouse file.

    python -m models.run_results --warehouse warehouse/linebreaker.duckdb --out docs/results

Reads the scored predictions in the warehouse and writes `results.md` and the
charts. Only averages, counts and charts are written, so the output is safe
to publish.
"""

import argparse
from pathlib import Path

import duckdb

from models import results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--warehouse", required=True, help="path to the DuckDB warehouse file")
    parser.add_argument("--out", default="docs/results", help="folder for the report and charts")
    args = parser.parse_args()

    con = duckdb.connect(args.warehouse, read_only=True)
    for path in results.write_report(con, Path(args.out)):
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
