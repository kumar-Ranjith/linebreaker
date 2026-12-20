# LineBreaker

**Status: in development.** The repo setup and the daily odds pull script are
in place. Nothing else below the "Plan" heading is built yet.

## The question

How close can a model built on public NBA data get to sportsbook lines for
NBA player stats and game outcomes, and where does it beat or lose to a naive
recent-average baseline?

LineBreaker is a data engineering and machine learning portfolio project. The
goal is to predict player stats and team game outcomes before tip-off, save
every prediction with a timestamp, and score each one against three
references: the sportsbook line, a last-10-games average, and the actual
result. The results will be published whichever side wins.

## What this is not

It is not a betting tool. There is no prediction page, no picks, no betting
advice and no profit claims.

## What is in the repo today

- Folder layout, linting (ruff), tests (pytest) and pre-commit hooks
- A test that confirms git ignores data, secrets and model artifacts
- `ingest/odds_pull.py`, the pull of game lines and player points props from
  The Odds API, once per game shortly before tip, with a credit floor so it
  cannot overspend. It also saves Kalshi and Polymarket moneylines
- `ingest/bdl_lines_pull.py`, pregame snapshots of game odds and player props
  from balldontlie, being trialled as a second line source
- `ingest/bdl_stats_pull.py`, the nightly pull of player game stats, which
  only marks a date done once every game is final and every page is saved
- `ingest/bdl_injuries_pull.py`, a timestamped snapshot of the injury report
- `transform/spark/odds_lines.py`, the Silver job for saved lines: game lines
  and player prop lines, one row per snapshot, with the main line marked where
  a book lists several
- `transform/spark/player_game.py`, the first Silver job: Spark reads the raw
  stats and upserts an Apache Iceberg table (one row per player per game) in
  private object storage, which DuckDB can then read
- `transform/spark/game.py`, the Silver job for games (tip time, final
  score) and teams
- `docs/decisions.md`, a running log of design choices and problems

## Plan

The stages, in order.

| Stage | What | State |
|---|---|---|
| 0 | Repo setup | In place |
| 1 | Collect odds and NBA stats daily with GitHub Actions | In progress |
| 2 | Silver layer: PySpark and Apache Iceberg | In progress |
| 3 | Gold layer: dbt star schema in DuckDB | Not started |
| 4 | Player stat models | Not started |
| 5 | Team models: total, spread, win probability | Not started |
| 6 | Nightly automation with Airflow | Not started |
| 7 | Results and write-up | Not started |

### Planned line data coverage

The free tier of The Odds API limits which sportsbook lines can be saved. The
plan is to save game lines (moneyline, spread, total) and player points props
only. Every other stat will be scored against the baseline and the actual
result, with no sportsbook comparison.

## Setup

Requires Python 3.11.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,spark,warehouse]"   # Spark needs Java 17
pre-commit install
cp .env.example .env    # then add your own Odds API key
pytest
```

## Folders

```
ingest/            pulls from The Odds API and balldontlie
transform/spark/   bronze to silver jobs
dbt/               star schema, tests, docs
models/            training and prediction code
dags/              Airflow DAG
scripts/           one-off and reporting scripts
tests/             pytest
docs/              decisions log, diagrams, result charts
```

## Data and credit

NBA stats come from the [balldontlie API](https://www.balldontlie.io). Odds
come from [The Odds API](https://the-odds-api.com). Neither source's data is
committed to this repo or redistributed. Only aggregate results, such as
error metrics and charts, are published.
