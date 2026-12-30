"""Write the per-player predictions page from a warehouse file.

    python -m models.run_outlook --warehouse warehouse/linebreaker.duckdb \
        --out warehouse/outlook.html

The page holds player names, lines and predictions, so write it somewhere git
ignores. It is not part of the results report.
"""

import argparse
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from models import outlook


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--warehouse", required=True, help="path to the DuckDB warehouse file")
    parser.add_argument("--out", required=True, help="path of the HTML file to write")
    args = parser.parse_args()

    con = duckdb.connect(args.warehouse, read_only=True)
    page = outlook.build(con, datetime.now(UTC))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
