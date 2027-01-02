# LineBreaker

**Status: in development.** Data collection, the Silver layer, the dbt
warehouse and the predictions run nightly in the cloud. A first results
report on four seasons of backtests is in
[`docs/results/results.md`](docs/results/results.md): the blended model
beats both naive baselines (the average and the median of a player's last
10 games) on all seven player stats, and on player points it sits between
the baselines and the sportsbook line. Very few games have a
saved line yet, and live predictions have only just started, so the
comparison with sportsbooks is still thin. A first draft of the write-up is
in [`docs/case_study.md`](docs/case_study.md); its results section will be
rewritten when more lines have been saved. See the plan below.

## The question

How close can a model built on public NBA box score stats get to sportsbook lines for
NBA player stats and game outcomes, and where does it beat or lose to a naive
recent-average baseline?

LineBreaker is a data engineering and machine learning portfolio project. The
goal is to predict player stats and team game outcomes before tip-off, save
every prediction with a timestamp, and score each one against three
references: the sportsbook line, a last-10-games average, and the actual
result. The results will be published whichever side wins.

## How it fits together

![Architecture: two APIs on the left, raw files, Silver tables, the warehouse, models and the results report, all run by GitHub Actions](docs/architecture.png)

Two APIs are pulled on a schedule and saved unchanged. PySpark cleans the
raw files into Apache Iceberg tables. dbt builds a star schema, the model
features and the scores in DuckDB. The models read the features and save
their predictions before tip-off; the next night's build scores them. A
small Cloudflare Worker starts each run on time, and two small workflows
open an issue if a run fails or never starts. The picture is drawn by
`scripts/architecture_chart.py`.

## Results so far

Backtest on four seasons, mean absolute error (lower is better). Each
prediction comes from a model trained only on earlier games.

| Market | Last-10 average | Last-10 median | Blend |
|---|---|---|---|
| Points | 4.670 | 4.720 | 4.439 |
| Rebounds | 1.934 | 1.946 | 1.836 |
| Assists | 1.364 | 1.355 | 1.281 |
| Threes | 0.894 | 0.868 | 0.823 |
| Steals | 0.717 | 0.675 | 0.637 |
| Blocks | 0.516 | 0.442 | 0.419 |
| Turnovers | 0.903 | 0.878 | 0.819 |
| Game total | 15.84 | | 15.03 |
| Home margin | 11.78 | | 11.27 |
| Home win chance (Brier score) | 0.226 | | 0.210 |

Against the sportsbooks the sample is still small. On the 484 backtest
player games with a saved points line, the line misses by 4.84, the blend
by 4.92 and the last-10 average by 5.14. On 40 games with a moneyline the
books score 0.211 (Brier), the blend 0.226. Live predictions, saved before
tip-off since 2026-12-21, are reported apart. Every table, the live numbers
and the charts are in [`docs/results/results.md`](docs/results/results.md).

## The predictions page

Since 2026-12-30 the project also shows its work per player:
[LineBreaker predictions](https://ranjith-kumar.com/projects/linebreaker/predictions/). For each
coming game it lists the players expected to play with the sportsbook points
line (where one was saved), the model's prediction, the gap between the two,
the player's last-10 average, his past games against the opponent, and how
far the model and the line have each missed on him before. The six stats
without a line show the model's forecast of his average. The morning after,
the same table shows what happened. It is rebuilt every morning and again
about an hour before the first tip-off, once that night's lines are in.

## What this is not

It is not a betting tool. The page shows numbers and makes no pick: there is
no "over" or "under" label, no ranking by the size of a gap, no betting
advice and no profit claim. It says at the top that in testing the model has
been less accurate than the sportsbook line.

## What is in the repo today

- Folder layout, linting (ruff), tests (pytest) and pre-commit hooks
- A test that confirms git ignores data, secrets and model artifacts
- `ingest/odds_pull.py`, the pull of game lines and player points props from
  The Odds API, once per game shortly before tip, with a credit floor so it
  cannot overspend. It also saves Kalshi and Polymarket moneylines, spreads
  and totals
- `ingest/bdl_lines_pull.py`, pregame snapshots of game odds and player props
  from balldontlie. It ran for a one-week trial that ended on 2026-12-26 and
  is no longer scheduled
- `ingest/bdl_stats_pull.py`, the nightly pull of player game stats, which
  only marks a date done once every game is final and every page is saved
- `ingest/bdl_injuries_pull.py`, a timestamped snapshot of the injury report
- `ingest/bdl_schedule_pull.py`, the morning pull of upcoming games, so a
  line or a prediction can be tied to a game before it is played
- `ingest/bdl_backfill.py`, a backfill of past seasons that works to a time
  budget each night and carries on where it stopped
- `scheduler/`, a small Cloudflare Worker that starts the GitHub Actions
  workflows on time, because GitHub's own cron skipped most starts. The
  workflows themselves live in a private repo next to the raw data; two of
  them open an issue when a run fails or when the nightly run is missing
- `transform/spark/odds_lines.py`, the Silver job for saved lines: game lines
  and player prop lines, one row per snapshot, with the main line marked where
  a book lists several
- `transform/spark/player_game.py`, the first Silver job: Spark reads the raw
  stats and upserts an Apache Iceberg table (one row per player per game) in
  private object storage, which DuckDB can then read
- `transform/spark/game.py`, the Silver job for games (tip time, final
  score) and teams
- `transform/spark/team_game.py`, team totals per game summed from player
  rows, with an estimate of possessions and ratings per 100 possessions
- `transform/spark/injuries.py`, the Silver job for injury snapshots
- `transform/spark/odds_names.py`, which matches sportsbook events and player
  names to the ids used everywhere else, and never guesses when a name is
  unclear
- `transform/spark/checks.py`, nightly checks that fail the run when a Silver
  table breaks a rule, such as two rows for one key or a player who played
  but has no points
- `dbt/`, the Gold layer so far: a dbt project on DuckDB that reads the Silver
  tables directly and builds a star schema (team, game, date, player with team
  history, book and market dimensions; player game, team game and line facts;
  injury status before each game), with tests on keys, joins and market names.
  It is rebuilt every night after the Silver load and saved as one DuckDB file
  in private storage. It also reads the saved predictions and scores them
  against the actual result, the baseline and the line. Every source, seed
  and model has a description, so `python scripts/run_dbt.py docs generate`
  gives browsable docs. The lineage below is drawn from dbt's own manifest
  by `scripts/lineage_chart.py`

  ![dbt lineage: Silver tables on the left, scores on the right](docs/lineage.png)

- `dbt/models/features/`, the feature tables: one row per player per game
  and one row per game, played or upcoming. Rolling averages, rest days, team
  and opponent form, and regular players missing on each side, using only
  games that started earlier. Tests fail the build if a feature ever includes
  the game being predicted
- `dbt/models/marts/fct_player_outlook.sql`, the table behind the
  predictions page: one row per player, game and stat with the prediction,
  the line, recent form, past games against the opponent and both track
  records. A test fails the build if a track record ever uses a game that
  had not started yet. `models/outlook.py` turns it into the page's tables,
  and a test checks the page uses no pick wording
- `models/`, the models: a walk-forward backtest that trains on earlier games
  and predicts later ones. Player models (Ridge regression, gradient
  boosting, a count model and a blend of them all) cover seven stats and
  four combos; DraftKings and FanDuel fantasy points are added up from the
  stat predictions. Team models cover the game
  total, the home margin and the home team's chance of winning (logistic
  regression, with a calibration table and chart). Each is scored next to a
  naive baseline (player stats have two: the average and the median of the
  last 10 games) and, where a line was saved, next to the sportsbooks and the
  Kalshi and Polymarket numbers (win chance, and total and margin from
  2026-12-26 on; 21 games had them by 2026-12-27). Predictions are saved as append-only files. `models/run_results.py`
  turns the scored predictions into the results report: tables and charts
  of averages only, with live and backtest kept apart. The same tables are
  saved as [`docs/results/results.json`](docs/results/results.json)
  The latest report, on four seasons of games, is in
  [`docs/results/results.md`](docs/results/results.md)
- `docs/decisions.md`, a running log of design choices and problems
- `docs/case_study.md`, a draft case study: the question, the build, one
  schema decision, one data problem and the results so far

## Plan

The stages, in order.

| Stage | What | State |
|---|---|---|
| 0 | Repo setup | In place |
| 1 | Collect odds and NBA stats daily with GitHub Actions | Running nightly; three past seasons backfilled |
| 2 | Silver layer: PySpark and Apache Iceberg | Running nightly |
| 3 | Gold layer: dbt star schema in DuckDB | Built: star schema, tests, docs and lineage; builds nightly |
| 4 | Player stat models | In progress: features, backtest, models for seven stats, four combos and fantasy points (DraftKings, FanDuel) |
| 5 | Team models: total, spread, win probability | In progress: models and scoring built; total, margin and win chance beat their baselines in the backtest; too few games with a line to compare with sportsbooks yet |
| 6 | Nightly automation: predict and score in the nightly run | Running nightly: predicts upcoming games and scores the finished ones; seven nights in a row (2026-12-23 to 2026-12-29) ran without a manual fix |
| 7 | Results and write-up | In progress: results report and charts saved; case study drafted, final results to come |

### Nightly run history

![Run history of the nightly workflow on GitHub Actions, 2026-12-23 to 2027-01-01: every run green except one manual run](docs/run_history.png)

The nightly workflow's runs from 2026-12-23 to 2027-01-01, as GitHub
Actions lists them (times shown in UTC). Each night has two rows. The
10:23 run is the real one: the Cloudflare Worker starts it through
GitHub's API, which is why GitHub labels it "Manually run". The "Scheduled"
run later in the day is GitHub's own cron, kept as a backup. All ten
nightly runs and all ten backups are green. The other rows are runs
started by hand during development. One of those is red: the first load
of all four seasons, where a dbt test that caps the number of regular
players on a team met a real team above the cap. The cap was a guess and
the data was right, so it was raised (see `docs/decisions.md`), and the
rerun 14 minutes later passed.

### Line data coverage

Lines come from the free plan of The Odds API, which limits what can be
saved: game lines (moneyline, spread, total) and player points props from
sportsbooks, plus the same three game markets from the prediction markets
Kalshi and Polymarket where they list them. Every other stat will be scored against the baseline and the
actual result, with no sportsbook comparison. A saved line is a snapshot from
before tip-off: 30 to 60 minutes before the first game of a slate and up to
ten hours before later games (about two hours for a typical game). It is
not the closing line.

## Setup

Requires Python 3.11.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -c constraints.txt -e ".[dev,spark,warehouse,models]"   # Spark needs Java 17
pre-commit install
cp .env.example .env    # then add your own keys
pytest
(cd scheduler && node --test)    # tests for the scheduler Worker, needs Node
```

The tests need no keys and no data: they run on small made-up files.

`constraints.txt` pins every package to the exact version the nightly run
uses, so a new release of a library cannot change a run on its own.

## Running the pipeline

The nightly workflow runs the steps below in this order. To run them
yourself you need your own keys in `.env`: The Odds API, balldontlie (a paid
tier for player stats) and an S3-compatible bucket for the Silver tables
(the project uses Cloudflare R2).

```bash
# 1. Collect: raw files, saved unchanged
python -m ingest.bdl_stats_pull --out raw/bdl --days-back 3
python -m ingest.bdl_schedule_pull --out raw/bdl --days-ahead 3
python -m ingest.bdl_injuries_pull --out raw/bdl
python -m ingest.odds_pull --out raw/odds --window-hours 10 --trigger-minutes 60

# 2. Clean: raw files to Silver Iceberg tables, then the checks
python -m transform.spark.game --raw raw/bdl
python -m transform.spark.player_game --raw raw/bdl
python -m transform.spark.team_game
python -m transform.spark.injuries --raw raw/bdl --days-back 5
python -m transform.spark.odds_lines --raw raw/odds --days-back 5
python -m transform.spark.odds_names
python -m transform.spark.checks

# 3. Warehouse: star schema, features and scores in one DuckDB file
WAREHOUSE_PATH=warehouse/linebreaker.duckdb python scripts/run_dbt.py build

# 4. Models: backtests, tonight's predictions, the results report
python -m models.run_backtest --warehouse warehouse/linebreaker.duckdb --out r2
python -m models.run_team_backtest --warehouse warehouse/linebreaker.duckdb --out r2
python -m models.predict_live --warehouse warehouse/linebreaker.duckdb --out r2
python -m models.run_results --warehouse warehouse/linebreaker.duckdb --out docs/results
```

Saved predictions are scored by the next warehouse build, so run step 3
again before the results report.

## Folders

```
ingest/            pulls from The Odds API and balldontlie
transform/spark/   bronze to silver jobs
dbt/               star schema, tests, docs
models/            training, backtesting and saving predictions
scheduler/         Cloudflare Worker that starts the workflows (JavaScript)
scripts/           one-off and reporting scripts
tests/             pytest
docs/              decisions log, diagrams, result charts
```

## Limits

- Lines are saved for game markets and player points only. The other six
  player stats, the combos and fantasy points are scored against the
  baselines and the actual result, with no sportsbook comparison.
- A saved line is a pregame snapshot, not the closing line, which is a
  harder target.
- Lines have only been saved since late December 2026, so every comparison
  with the sportsbooks and the prediction markets rests on a small sample.
- Team possessions are estimated from box score totals; the stats source
  has no possessions field.
- Fantasy point predictions leave out the DraftKings double-double and
  triple-double bonus, so they run about 0.1 points low.
- Injury information for upcoming games comes from the pregame injury
  report as it stood when the snapshot was saved.

## Data and credit

NBA stats come from the [balldontlie API](https://www.balldontlie.io), on a
paid subscription. Odds come from [The Odds API](https://the-odds-api.com).
Neither source's data is committed to this repo, and none of it is offered
as a file, feed or API. The results report holds aggregate results only:
error metrics and charts. The predictions page shows each night's lines and
predictions as a rendered web page, which The Odds API's terms allow (their
terms page dated 2026-08-31 permits showing odds, and values worked out from
them, on a website).
