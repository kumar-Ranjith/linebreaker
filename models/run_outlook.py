"""Write the per-player predictions page from a warehouse file.

    python -m models.run_outlook --warehouse warehouse/linebreaker.duckdb --out warehouse/outlook

Writes two files into the folder: `page.html`, a whole page to open locally,
and `fragment.html`, the tables alone, which the site places inside its own
page. Both hold player names, lines and predictions, so write them somewhere
git ignores. They are not part of the results report.
"""

import argparse
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from models import outlook


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--warehouse", required=True, help="path to the DuckDB warehouse file")
    parser.add_argument("--out", required=True, help="folder for page.html and fragment.html")
    args = parser.parse_args()

    con = duckdb.connect(args.warehouse, read_only=True)
    page, fragment = outlook.build(con, datetime.now(UTC))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, text in (("page.html", page), ("fragment.html", fragment)):
        (out / name).write_text(text, encoding="utf-8")
        print(f"wrote {out / name}")


if __name__ == "__main__":
    main()
