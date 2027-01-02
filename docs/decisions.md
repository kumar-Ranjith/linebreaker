# Decisions and problems

Plain-language notes on each design choice and each problem hit while building
LineBreaker. Newest at the bottom. Each entry says what was chosen, why, and
what was given up.

---

## Decided

### 2026-12-19: No data in the public repo
`data/`, `warehouse/`, `raw/`, `mlruns/` and `models/artifacts/` are in
`.gitignore`, and a test (`tests/test_repo_setup.py`) asks git directly whether
sample paths in each would be ignored.

Why: NBA.com stats are for private, non-commercial use, and The Odds API does
not allow its raw data to be redistributed. Only aggregate results (error
metrics and charts) are published.

Given up: nobody can clone the repo and rerun the results without pulling
their own data.

### 2026-12-19: Dependencies are added stage by stage
`pyproject.toml` lists only what the current stage uses. Spark, dbt, Airflow
and scikit-learn are added when their stage starts.

Why: the dependency list should describe what the repo does today, and a
smaller install is easier to debug.

---

### 2026-12-19: Each game's lines are pulled once, in the last run before tip
Replaced on 2026-12-20, see "Lines are pulled close to tip" below.

The odds pull runs twice a day, about 16:00 and 21:30 UTC. Each run pulls
only games that tip off inside its window and have not been pulled before.

Why: a single run at 21:00 UTC is 4pm Eastern, after weekend afternoon games
have started. On the first Sunday checked, two of ten games tipped before
21:00 UTC. Pulling once per game keeps credit use near one pull per game.

Given up: the saved line is a snapshot from up to a few hours before tip, not
the closing line. Results must say which snapshot the model is compared with.

### 2026-12-19: The pull workflow lives in the private data repo
The scheduled GitHub Actions workflow is in the private data repo. It checks
out this public repo for the script and commits the raw JSON to itself.

Why: it can push with the built-in token, so there is no extra access token
to manage, and run logs stay private, which suits the rule against
redistributing raw odds.

Given up: the workflow file is not visible in this repo.

### 2026-12-19: NBA stats come from balldontlie, not stats.nba.com
Player game stats and injuries come from the balldontlie API, which needs a
paid tier for player stats.

Why: the whole pipeline should run in the cloud without a personal computer.
stats.nba.com often blocks requests from cloud servers, and balldontlie is a
keyed API meant to be called from anywhere. It also uses the same player and
game ids across stats and lines.

Given up: the project is no longer built only on free data. The README must
say so. There is no possessions field, so possessions are estimated from box
score totals.

### 2026-12-20: A stats date is only marked done when it is complete
The stats pull writes each game date into a temporary folder, renames it into
place after every page is saved, then adds a `_SUCCESS` file. It skips a date
if any game is not final. Each night it retries the last three dates.

Why: a run that fails part way must not leave a date that looks finished, and
a missed night should heal itself without anyone stepping in.

Given up: a date with a late-finishing game waits until the next run.

### 2026-12-20: Injury reports are saved as timestamped snapshots
Each run saves the whole injury report as it stood at that moment.

Why: the report only shows the present and cannot be pulled for a past date.
A model may only use a snapshot taken before the game it predicts, so the
pull time is part of the file name.

Given up: there is no injury history from before the first snapshot.

### 2026-12-20: Silver tables live in object storage, with a file-based catalog
Silver Iceberg tables are written to a private Cloudflare R2 bucket. The
Iceberg catalog is the "Hadoop" kind: the table list and each table's history
are plain files in the bucket, with no catalog server.

Why: the pipeline runs on cloud runners that are wiped after every job, so
tables kept on local disk would not survive to the next night. Object storage
keeps them, which is what makes upserts and table history meaningful. A
file-based catalog needs nothing extra to run or pay for.

Given up: a file-based catalog is not safe with two writers at once, because
object storage has no atomic rename. One nightly job writes at a time, and the
workflows share a concurrency group so runs cannot overlap.

Checked: Spark 4.0.5 with Iceberg 1.12.0 wrote the table and merged the same
day twice without adding rows, and DuckDB 2.0.1 read it back from the bucket.

### 2026-12-20: Problem: minutes arrive as text in two formats
Minutes come as "35:31" on most rows and as a bare number like "0" or "30" on
others. The first parser assumed a seconds part was always there and failed on
the bare numbers. Tests caught it before any real load.

Fix: read the part before the colon as minutes and the part after as seconds
if it exists. Anything missing or not a number counts as 0. A `played` column
is true when minutes are above 0.

### 2026-12-20: Rows for players who did not play are kept
The source includes rows with zero minutes for players who were on the roster
and did not play. Recent games carry more of these rows than older games.

Why keep them: they separate "did not play" from "not on the team", which the
scoring step needs. Because older games list fewer of them, nothing downstream
may count rows per game as a measure of roster size. Use `played` instead.

### 2026-12-20: Problem: game odds were cut off at 100 rows
The first real balldontlie pull saved one page of game odds. The response had
exactly 100 rows and a `next_cursor`, so the rest of the night was never
fetched: one game had 6 vendor rows where the others had 11 or 12. The props
call followed the cursor; the game odds call did not, and the made-up test
response was too small to show it.

Fix: game odds use the same cursor loop as every other paged call, and each
page is saved as its own file. A test now serves game odds in three pages.

### 2026-12-20: Prediction markets are saved next to the sportsbooks
The odds pull makes one extra call for the exchanges region of The Odds API,
which carries Kalshi and Polymarket, and saves their moneylines.

Why: prediction market prices are a second public reference for win
probability, alongside sportsbook moneylines. A test call returned both for
all ten games that day.

Given up: one more credit per paid run. Only the moneyline is requested from
that region, because every extra market costs another credit; their spreads
and totals are not saved from this source.

### 2026-12-20: Lines are pulled close to tip, from a half-hourly job
The lines job now starts every half hour through the afternoon and evening
(US time) instead of twice a day. Most starts find nothing due and stop after
one free call.

- balldontlie: every game that tips within 90 minutes is pulled on every
  start, so a game gets up to three snapshots and the last is within about
  half an hour of tip. Props files are gzipped.
- The Odds API: still one pull per game, because credits are limited. A start
  only spends credits when a game not yet pulled tips within 90 minutes, and
  it then takes every game of the next 4 hours in the same run.

Why: on the first day of scheduled runs, GitHub started the two daily jobs
about 4 and 5 hours late. The afternoon run landed 15 minutes before the
first tip; a little later and those pregame lines would have been lost. The
same run also saved the late games' lines about 5 hours before they tipped.
A late or skipped start is now covered by the next one.

Given up: more workflow starts (about 27 a day, most under a minute), more
raw files, and The Odds API snapshot can still be up to 4 hours before tip.
Pulling The Odds API at every tip time would cost about 4 credits per tip
time and run past the monthly allowance. The saved lines are still pregame
snapshots, not closing lines.

### 2026-12-20: The Odds API is the line source
After the balldontlie trial week, lines come from The Odds API free plan only:
moneyline, spread, total and player points props from sportsbooks, plus
Kalshi and Polymarket from the exchanges region.

Why: the balldontlie tier that includes odds and props costs four times the
stats tier, which is more than this project should spend on one input.

Given up: no sportsbook line for rebounds, assists, threes, steals, blocks or
the combos. Those markets are scored against the baseline and the actual
result only. The Odds API uses names, not ids, so a tested name mapping to
balldontlie ids is now required. Lines from the trial week of balldontlie are
a small dated sample and are not a basis for results.

### 2026-12-20: Problem: odd source values could stop or mislead the Silver load
Edge case tests for the three Silver tables turned up values the real data has
not sent yet but that the jobs handled badly:

- A game date that could not be read stopped the whole load.
- Minutes text of "NaN" or "Infinity" became a real not-a-number value, and the
  row counted as played. Negative minutes were kept.
- A player row with no team, or a team on neither side of the game, was marked
  as the away team and given the home team as its opponent.
- A game with no status had a null `is_final`.
- A raw folder with an unreadable date in its name stopped the load.

Fix: unreadable dates become null and the row is kept; minutes that are not a
real, non-negative number count as 0; home flag and opponent are null when the
side is unknown; a missing status is not final; an unreadable folder is
skipped with a warning. None of the 13,149 rows loaded so far is affected.

Known and left as is, each pinned by a test: a counting stat or score sent as
a decimal or as text is saved as null, not converted; a page that is not valid
JSON is read as zero rows; a row the source later removes stays in Silver,
because MERGE never deletes.

### 2026-12-20: Silver tables for The Odds API lines
Two Iceberg tables hold the saved lines. `odds_game_line` has one row per
game, book, market, outcome and snapshot. `odds_prop_line` has one row per
game, book, market, player, line and snapshot, with the over and under prices
side by side. Teams and players are still names; matching them to ids is the
next step.

- The snapshot time is part of each key, so a later pull of the same game is
  a new row and never overwrites an earlier one. The response does not carry
  its own pull time, so the time is read from the file path.
- One book lists a ladder of lines for each player (in the first real file,
  738 lines for 110 players). Every line is kept, and `is_main_line` marks the
  one priced closest to even. On the first day this matched another book's
  single line for 102 of 110 players and was one point away for the rest.
- The same book listed a line twice at different prices for two players. The
  copies are paired in the order listed and the pair closest to even is kept.

Problem met: MERGE refused to run because the snapshot time, which is in the
match condition, came from `input_file_name()`, and Spark treats that as
non-deterministic. The hidden `_metadata.file_path` column gives the same path
and is deterministic.
### 2026-12-20: Problem: the injury snapshot was rate limited and nobody was told
On the first run of the new lines job, the injury snapshot got HTTP 429 (too
many requests) and saved nothing. Each script waits between its own calls, but
the injury script started straight after the lines script, which had just
used the minute's allowance. The step is allowed to fail without stopping the
job, so the run still showed as a success.

Fix: the shared client waits and tries again on a 429, three times, for more
than a minute in total. Any other error still fails at once. The workflow now
ends with a step that fails the run if a balldontlie step failed, after the
files that were saved have been committed, so a failure sends a notification.

### 2026-12-20: Sportsbook names are matched to ids by a name key, never by a guess
The Odds API gives team and player names; the rest of the lake uses
balldontlie ids. Two lookup tables connect them: one from an event to a game
(same home team, same away team, same US Eastern date) and one from a player
name to a player id.

A player name is reduced to a key: lower case, no accents, no punctuation, no
Jr or III. That matched 115 of the 118 names on the first day. The other three
were short names (Ace, Alex, Herb) and sit in a small hand-kept alias list. If
two players share a key, the one who has played for a team in that game wins.
If that does not settle it, the id is left empty and the name is logged.

Why not fuzzy matching: a near-miss match would attach one player's line to
another player's stats without any error. An empty id is visible and gets
fixed with one alias line. The job fails if more than 5% of names are empty.

### 2026-12-20: Possessions are estimated from the box score
balldontlie has no possessions field, so team rows carry an estimate:
FGA + 0.44 x FTA - OREB + TOV. The game figure is the average of the two
teams' estimates, and offensive and defensive ratings are points per 100 of
those. Across this season's 415 games the estimate averages about 100 per
team in regulation, and the two teams in a game differ by about 2.5.

Team rows are summed from player rows, not read from a separate endpoint.
Summed points equal the final score in all 830 team rows so far, which is now
a nightly check.

### 2026-12-20: Injury reports keep every snapshot
One row per player per snapshot, with the snapshot time in the key. Only a
plain "Out" status sets `is_out`; Doubtful and Questionable do not. The
original status and return date text are kept next to the typed columns.

### 2026-12-20: Nightly checks fail the run
After the Silver load, a job counts rows that break a rule: more than one row
per key, a player who played with no points, team points that do not match
the final score, a line saved after tip-off, and others. Any count above zero
fails the workflow run.

Why: the edge case tests showed that a change in the source format would turn
some values into nulls without an error. A check that fails loudly is the
guard against loading that quietly.

### 2026-12-20: Three past seasons are backfilled a bit each night
The model needs more history than one season. The 2023, 2024 and 2025 seasons
are pulled by a job that works to a time budget (40 minutes a night), newest
season first, and carries on where it stopped. It reuses the nightly pull's
per-date code, so a date is only marked done when every page is saved.

Why not one long run: at the trial rate limit the three seasons need about
ten hours of calls, more than one workflow run allows. On a night when older
dates were saved, the Silver jobs load every date, not just the last five.

### 2026-12-20: What balldontlie's terms allow
Read on 2026-12-20 at balldontlie.io/terms (dated the same day). Section 6
lets a subscriber store, analyse, publish and distribute the data, use it for
"model training, evaluation and backtesting", and keep using data already
downloaded after a subscription ends. No credit is required. The data may not
be described as official league data, and API keys may not be shared.

Decision: subscribe to the ALL-STAR tier (stats, games and injuries; no odds)
when the trial ends. Raw data still stays out of this repo: The Odds API does
not allow its raw data to be redistributed, and one rule for both sources is
simpler to keep than two.

Update 2026-12-28. The terms were read again (still dated 2026-12-20) with
one question: may the lines saved during the one-week trial of the odds
feed be kept now that the trial is over? The terms do not mention trials
at all. Section 6 says data lawfully obtained may be kept and used after
"your subscription or access ends", and section 17 says termination does
not take those permissions back. So the trial week's files stay in private
storage. They are not loaded or scored: 41 games is too few to compare on.
Kalshi's and Polymarket's own terms were not read, because the project
never calls either one; their numbers arrive through The Odds API and are
handled under its terms.

### 2026-12-21: Problem: GitHub's cron skipped most scheduled starts
The lines job was set to start every half hour so that each game's line is
saved close to tip-off. On the first evening GitHub made one scheduled start
out of about fifteen, and one game got no line at all. The nightly stats job
had also started five hours late.

Fix: the schedule moved out of GitHub. A small Cloudflare Worker
(`scheduler/`) runs on Cloudflare's cron and asks GitHub to start each
workflow through its API. GitHub still does all the work; only the clock
changed. A test start from the Worker reached GitHub within a minute.

The Worker holds a GitHub token that can do one thing: start workflows on the
data repo. GitHub's own cron stays on the stats job as a later backup, which
skips the backfill so it cannot run twice in a night.

Each half-hour start used about two Actions minutes even when no game was
close, which would have gone past the free monthly minutes. So before a lines
start the Worker asks The Odds API for the list of games, a call that costs no
credits, and starts nothing unless a game tips within 100 minutes. If that
call fails it starts the workflow anyway. This puts the Odds API key on
Cloudflare as an encrypted Worker secret, a third place next to the local
`.env` and the GitHub secrets. The Worker has no public address and logs only
an HTTP status, never the request URL.

### 2026-12-21: The DuckDB warehouse is a file in private object storage
The Gold layer is one DuckDB file, built by dbt each night inside the
workflow run and stored in the same private bucket as the Silver tables.
The other choice was MotherDuck, a hosted DuckDB.

Why the file: the data is small (about 100,000 player rows over four
seasons), so a full rebuild takes seconds. It adds no new service, account or
key, which matters for the weeks the pipeline runs unattended. And a failed
build leaves the previous file in place. MotherDuck would give a web query
page and no upload step; moving there later only needs the file loaded.

One thing a rebuild cannot recreate is a saved prediction. Predictions will
be written as append-only files in object storage first, and the warehouse
will read them from there.

### 2026-12-21: dbt reads Silver through iceberg_scan
dbt sources point at the Iceberg tables with DuckDB's `iceberg_scan`, so there
is no copy step between Spark and dbt. Staging models are views that only
pick and rename columns. Marts will be tables, so the finished file can be
read without access to the lake.

The storage keys reach dbt through environment variables whose names start
with `DBT_ENV_SECRET_`, which dbt keeps out of its logs. `profiles.yml` is
in the repo and holds no values.

### 2026-12-21: The star schema, and how player team history is built
The Gold layer has six dimensions (team, game, date, player, book, market)
and four facts so far (player game, team game, game line, player prop line).
The prediction facts come with the models.

`dim_player` keeps team history as one row per stint with a team, with
`valid_from` and `valid_to` dates (a type 2 history). The source has no trade
log, so stints are worked out from the games: a new stint starts whenever a
player's team differs from his previous game. 15 of 540 players have changed
teams this season.

`dim_market` is a small hand-kept seed file. The line facts are keyed by
`market_key`, so a new market is a new row there and a key in the pull
settings, not a new pipeline.

A line is saved before its game is played, and a game only reaches the lake
once it is final. So the line facts keep rows whose `game_id` is still empty,
and a test fails only when a line is more than four days old and still has no
game.

### 2026-12-21: Problem: one player listed for two teams on the same day
Building the team history showed a player with four stints in two months. On
one date the source listed him twice: in the game he played, and as a
did-not-play row in his former team's box score. That one extra row split his
history into two short, false stints.

Fix: when a player has more than one row on a date, only the row with the
most minutes counts towards team history. The stat row itself is kept in
`fct_player_game`, where it has no minutes and changes no totals. A test
checks that a player's stints never overlap and that he has exactly one
current team.

### 2026-12-21: Upcoming games are pulled each morning
The stats pull only saves a date once every game on it is final, so a game
that had not been played was in no table. A prediction for tonight needs
tonight's games, and a saved line needs a game to join to.

A new pull saves the games of today and the next two days each morning. The
Silver game table now holds upcoming games with `is_final` false. Two rules
keep it correct: of several copies of one game the finished one wins, then
the most recent schedule pull; and a finished game in the table is never
replaced by an older, unfinished copy. The source sends a 0-0 score for a
game not yet played, so the warehouse shows no score until a game is final.

### 2026-12-21: Injury status comes from the last report before tip-off
`fct_injury_before_game` gives, for each game, the players on the two teams
who were in the last injury report saved before tip-off and no more than 36
hours before it. A player not in that report was not listed as injured.

Limit: reports exist only from 2026-12-20, when the project started saving
them, and past reports cannot be pulled. The backfilled seasons have none.
For those, who was missing has to be worked out from the box scores.

### 2026-12-21: Lines are pulled 30 to 60 minutes before the first tip
The pull was triggered when a game was within 90 minutes of tip-off. That is
now 60, so a slate's first snapshot is taken 30 to 60 minutes before its
first game. It costs no extra credits.

Still a limit: one paid pull covers every game of the next four hours, so
later games on a slate get a line up to four hours early. Pulling each group
of tip times on its own, or a second time close to tip, would need more
credits than the free plan has. Results will state the gap between snapshot
and tip-off.

### 2026-12-21: Predict for everyone with recent games, score only those who played
A prediction is made for every player with recent games. It is scored only
if the player played. The model does not predict whether someone plays.

What this hides: a prediction for a player who then sits out is dropped, not
counted as an error. Results will report how many predictions were dropped
this way. Sportsbooks void a prop when the player does not play, so the
comparison with the line follows the same rule.

### 2026-12-21: Live and backtest predictions are kept apart
Every prediction carries a `prediction_mode`: `live` if it was saved before
tip-off, `backtest` if it was made later about a past game. The two are
reported separately. Live results are the stronger evidence, because they
cannot be tuned after the fact.

### 2026-12-21: Who is missing comes from box scores for past games
Injury reports only exist from 2026-12-20. For the three earlier seasons the
features use the box score: which of a team's regular players did not play.
For a game not yet played, the same feature is filled from the last injury
report before tip-off.

The two sources are not the same thing. The box score knows who sat; the
report knows who was listed as out beforehand, and players are sometimes
ruled out late. So the feature is cleaner in training than it will be live.
Results will say so, and live scores are reported apart from backtests.

### 2026-12-21: No Airflow
GitHub Actions runs every job and a Cloudflare Worker starts them on time.
Airflow would only be a local demo of the same tasks, not what runs the
pipeline, so it is left out and the project claims no Airflow work.

### 2026-12-21: Lines stay on the free plan
Lines closer to tip-off would need a paid plan. For now the project stays on
the free 500 credits and states the gap between each snapshot and tip-off.
To be looked at again once there are results.

### 2026-12-21: Features are read from the previous game's row
The feature table has one row per player per game, for games played and
games still to come. Rolling averages (last 5, last 10, season to date) are
first worked out as they stood right after each game a player played. A
game's features are then read from the newest such row that started before
it, with an asof join on tip-off time. A game's own stats can therefore
never be in its own features.

Two tests guard this. One checks the newest game behind each row started
earlier. The other works two features out again a different way, by joining
each row to strictly earlier games, and compares. Changing the join from
"before" to "at or before" on purpose made both fail on 9,148 rows.

For a game not yet played, the players offered are those now on each team
who were in a box score in the last 21 days. The last-10 average in this
table is also the baseline every model is scored against.

### 2026-12-21: How "regular players missing" is counted
A team's regulars for a game are the players whose latest earlier game was
for that team, within 30 days, and who averaged 20 or more minutes over
their last 10 games. That gives 7 or 8 regulars for most teams. The features
are how many of them are missing and the minutes and points they usually
bring, for the player's own team and for the opponent.

In finished games, teams missing 60 or more regular minutes scored about 3
fewer points and won about 40% of the time, against 52% at full strength, so
the feature carries a real signal.

Known gap between the two sources: box scores show 1.2 regulars missing per
team per game; the pregame injury report, on the few days it covers so far,
shows 0.6. The report misses late scratches and rest days, and only a plain
"Out" status counts. So a model trained on box scores will see fewer absences
live than it learned from. This will be measured again once there are more
days with both sources.

### 2026-12-22: Models are tested by walking forward through the games
The games are cut into 14-day blocks. For each block a model is trained on
every game before the block and predicts the games in it, then the next
block is added and the model is trained again. A game is never predicted by
a model that has seen it or anything after it. A test with a stand-in model
that records its training rows checks this.

Why not a random split: with rows shuffled, a model would train on games
played after the ones it is tested on, and look better than it can be live.

Only players who played are scored, and only once they have enough history
for the baseline to exist, so each model and the baseline are compared on
exactly the same rows.

### 2026-12-22: Predictions are append-only Parquet files
Each run writes one new file and never changes an old one. The path carries
the mode (`live` or `backtest`), the market and the time of the run. Writing
to a path that exists is refused. A prediction's id is a hash of the mode,
market, model, version, player and game, so the same prediction made by two
runs can be recognised.

### 2026-12-22: First points backtest (provisional)
Mean absolute error for points, on 13,251 player games from the 2025 and
2026 seasons: last-10 average 4.61, Ridge regression 4.56. Ridge was worse
than the baseline in the 2025 games (4.65 against 4.58), where it had little
to train on, and better in 2026 (4.52 against 4.62).

This is a first run, not a result: the past seasons are still being
backfilled, the Ridge penalty has not been tuned, and nothing has been
compared with sportsbook lines yet.

### 2026-12-22: Second backtest: gradient boosting and seven stats (provisional)
Gradient boosting was added next to Ridge, and Ridge now picks its penalty
from a short list each time it is trained, using the training rows only.
Mean absolute error on 13,251 player games:

| Stat | Last-10 baseline | Ridge | Gradient boosting |
|---|---|---|---|
| Points | 4.61 | 4.54 | 4.50 |
| Rebounds | 1.90 | 1.90 | 1.89 |
| Assists | 1.35 | 1.33 | 1.32 |
| Threes | 0.90 | 0.90 | 0.85 |
| Steals | 0.72 | 0.72 | 0.69 |
| Blocks | 0.50 | 0.53 | 0.45 |
| Turnovers | 0.92 | 0.90 | 0.88 |

Boosting beats the last-10 average on every stat, by 1% to 11% (but see the
entry on the median baseline below). Part of that gain
on the rare stats (blocks, steals, threes) is the measure, not basketball:
boosting is trained to make the absolute error small, which pulls its
predictions towards a player's typical game, while an average is pulled up
by his few big games. Ridge is no better than the baseline on rebounds,
threes and steals, and worse on blocks.

Against the sportsbook line for points, on the 114 player games that have
one so far: the line misses by 4.37, Ridge by 4.61, boosting by 4.76 and the
baseline by 4.83. The models were on the right side of the line 41% to 44%
of the time. The line is ahead, and 114 games are far too few to say by how
much.

Still provisional: the backfill is not finished and the boosting settings
are fixed, not tuned.

### 2026-12-22: Predictions and their scores are warehouse tables
`fct_prediction` reads every saved prediction file and keeps one row per
prediction. Runs only ever add files, so the same prediction can be saved
more than once; a backtest takes the copy from the latest run, and a live
prediction takes the last copy saved before tip-off. A "live" copy saved
after the game started is dropped.

`fct_prediction_score` puts each prediction next to what happened, the
last-10 average and the sportsbook line, for players who played. Three tests
tie it together: a live prediction predates tip-off, a backtest model's
training data ended before the game's date, and the baseline's saved
prediction equals the last-10 average in the feature table.

The scores in the warehouse match the ones the backtest printed, for all
seven stats and three models. So the numbers can be checked with SQL alone.

### 2026-12-22: Problem: "does this file exist" was always yes in object storage
The rule that a prediction file is never replaced was checked by asking
DuckDB for files matching the exact path. For a local path that works. For
object storage DuckDB answers with the path itself whether or not a file is
there, so the first save to the bucket was refused as already existing.

Fix: list the folder and look for the file name in the result.

### 2026-12-22: Edge case review of the features and models
The feature tables and models were tested on made-up rows built to break
them, and the real tables were searched for values that should not exist.
Four problems were found and fixed.

1. **Predictions below zero.** Ridge predicted as low as -1.3 points, and
   both models went below zero on every stat for players who barely play.
   Predictions are now cut off at zero, and a warehouse test fails on any
   saved prediction below zero.
2. **A player in two box scores on one day.** The did-not-play row for a
   former team got a feature row whose "previous game" was the game he
   played the same day. That row is never scored, but it broke the rule that
   features come from an earlier day. The feature table now keeps one game
   per player per day, and a test checks every row rests on an earlier date.
3. **A regular traded to tonight's opponent.** Playing for the other side
   counted as "not missing" for his old team. The check now needs him to
   have played for the team in question. No such game is in the data yet.
4. **A feature with no values.** Gradient boosting crashed when a feature
   was empty in every training row. Such a feature is now left out of that
   training block.

Also changed: the start time used to order games had a fallback that
depended on the time zone of the machine. It is now the same everywhere.
No game in the data lacks a tip-off time, so no number changed.

The dbt project now has eight tests on made-up rows (trades, returns to a
team, back-to-backs, postponed games, reports saved after tip-off, copies of
one prediction) and the Python tests cover the same kind of cases.

### 2026-12-22: Problem: the average is a soft baseline for stats that are often zero
Mean absolute error is smallest for a forecast of the middle value, not the
average. For stats where most games are 0 or 1, a player's average sits
above his typical game. So a model can beat the last-10 average without
knowing anything new.

Check: a second naive forecast, the median of the last 10 games.

| Stat | Last-10 average | Last-10 median | Ridge | Gradient boosting |
|---|---|---|---|---|
| Points | 4.61 | 4.65 | 4.53 | 4.50 |
| Rebounds | 1.90 | 1.92 | 1.90 | 1.89 |
| Assists | 1.35 | 1.34 | 1.33 | 1.32 |
| Threes | 0.90 | 0.87 | 0.90 | 0.85 |
| Steals | 0.72 | 0.68 | 0.72 | 0.69 |
| Blocks | 0.50 | 0.43 | 0.53 | 0.45 |
| Turnovers | 0.92 | 0.90 | 0.90 | 0.88 |

For steals and blocks the plain median beats both models. The earlier entry
that said boosting beat the baseline on all seven stats was true against
the average and misleading: on steals and blocks the models have learned
nothing a median does not already give. Both baselines are now scored in
every backtest and both will be reported.

### 2026-12-22: Is the edge over the baseline more than luck?
Each backtest now gives a 95% range for a model's error minus the
baseline's, found by redrawing whole game dates many times (players on the
same night are not independent). Against the last-10 average, boosting's
edge is clear of zero for points (-0.11, range -0.15 to -0.06), assists,
threes, steals, blocks and turnovers. For rebounds it is not (-0.01, range
-0.03 to +0.01): there the model and the average cannot be told apart.

Other things the review showed, not yet acted on:
- Boosting's points predictions run about 0.5 low on average, because it
  aims at the middle value. Fine for absolute error, wrong for totals such
  as fantasy points, which will need the average.
- In a player's first game of a season, when his form is from the season
  before, every forecast is worse than usual: the baseline misses by 5.07
  points and boosting by 4.85, on 390 games. (This entry first had the two
  numbers the wrong way round; see the entry of the same day on a fallback
  that was built and removed.)
- The 2025 season is only backfilled to 2025-12-01, so all of this is
  still provisional.

### 2026-12-22: Live predictions are made once a day, in the morning run
After the warehouse is built, each model is trained on every finished game
and predicts the players in games that have not tipped off yet: tonight's
and the next two days'. The predictions are saved with the mode `live` and
the time they were made. The first ones were saved on 2026-12-22.

A game is predicted on up to three mornings. The warehouse keeps the last
copy saved before tip-off, so the one that counts is made on the morning of
the game, with that morning's injury report. A fresh injury snapshot is
taken at the start of the run for this reason.

The live run and the backtest share one function for training and
predicting, so a live prediction is made exactly the way a backtest one is.

What "live" does not mean: the prediction is made about 14 hours before an
evening game, not at tip-off. Late injury news is not in it.

### 2026-12-22: Combos are the sum of a model's predictions for the parts
Points + rebounds + assists and the three pairs are not modelled on their
own. `int_prediction_combo` adds up the same model's predictions for the
parts, for the same player and game, and only when every part is there.

Only forecasts of an average can be added up. The first boosting model aims
at a player's typical game, which is what the error measure rewards, and
runs about 0.5 points low on average. Adding three such forecasts would be
lower still. So a second boosting model was added, trained on squared error,
which aims at the average. Combos use it, Ridge and the last-10 average.

First combo scores (provisional, 13,251 player games, mean absolute error):

| Combo | Last-10 average | Ridge | Boosting (average) |
|---|---|---|---|
| Points + rebounds + assists | 6.04 | 5.91 | 5.97 |
| Points + rebounds | 5.55 | 5.46 | 5.50 |
| Points + assists | 5.07 | 4.97 | 5.02 |
| Rebounds + assists | 2.62 | 2.57 | 2.60 |

Ridge is best on all four. No sportsbook lines are saved for combos.

### 2026-12-22: Problem: a fallback built on a number read backwards
The edge case review reported that in a player's first game of a season the
baseline beat boosting, 4.85 against 5.07. A fallback was built on that:
every model would give the last-10 average for such games. The next
backtest got slightly worse, not better (boosting on points went from 4.501
to 4.507). Checking why showed the two numbers had been read in the wrong
order from a query result: the baseline was the 5.07.

The fallback was removed and the review entry corrected. What caught it was
rerunning the backtest after the change and comparing with the run before,
which is now done for every change to a model.

### 2026-12-22: Team models: total, margin and chance of winning
One row per game in `fct_game_features`: each team's last-10 scoring,
ratings, pace and win rate, rest days, and the regulars it is missing, all
read from games that started earlier. Three things are predicted, named as
the sportsbooks name them:

- `totals`: points both teams score together. Ridge and boosting.
- `spreads`: points the home team wins by. Ridge and boosting.
- `h2h`: the home team's chance of winning. Logistic regression.

Each has a naive baseline from the two teams' last 10 games: the sum of
their scoring averages, half the gap between their average margins, and the
average of the home team's win rate and the away team's loss rate.

A chance of winning is scored with the Brier score (the squared gap between
the chance given and what happened; always saying 50% scores 0.25) and log
loss, and checked with a calibration table: of the games given about 70%,
did about 70% go that way?

First results (provisional: 450 games, 425 of them from this season; lower
is better):

| Market | Baseline | Ridge | Boosting | Logistic |
|---|---|---|---|---|
| Total, mean absolute error | 15.57 | 15.22 | 16.17 | |
| Margin, mean absolute error | 11.13 | 11.08 | 11.85 | |
| Win chance, Brier score | 0.224 | | | 0.227 |

No team model beats its baseline yet. Ridge is level with it on both (the
95% range of the difference includes zero), boosting is worse, and the win
model is slightly worse than the baseline and too sure of itself at the top:
of 42 games it gave the home team 80% or more, the home team won 69%. A few
hundred games is little for 22 features. The backfill of three more seasons
should show whether more history changes this. Only nine scored games have
a saved line so far, too few to compare with the books.

### 2026-12-22: The market's number for a game
`fct_game_consensus_line` gives one number per game and question. For the
chance of winning, each book's two moneyline prices are turned into chances.
They add up to more than 100%; the extra is the book's margin. Each pair is
scaled to add up to exactly 100%, then the middle book is taken. Kalshi and
Polymarket are kept as a second, separate number, so the models can be
scored against sportsbooks and prediction markets side by side. Only each
book's last snapshot before tip-off is used. Scaling is the simplest way to
take out the margin; it treats favourite and underdog alike, which real
books do not quite do.

### 2026-12-22: Problem: the win model was far too sure of itself
The first logistic regression gave 59 games an 80% or better chance for the
home team, and the home team won 68% of them. Its Brier score (0.236) was
worse than the baseline's (0.224). With a few hundred games and 22 features
the model fitted noise.

Fix: how hard the model is held back is now chosen inside the training games
only, by holding parts of them out in turn. It is never chosen by looking at
the games being predicted. The Brier score improved to 0.227: better, still
not ahead of the baseline.

### 2026-12-22: Problem: a team with no games got a 95% baseline
The baseline chance of winning is kept between 5% and 95% with `greatest`
and `least`. In DuckDB those skip empty values, so a team with no earlier
game, whose win rate is empty, came out at 95% instead of empty. A test on
made-up rows caught it before any such game was scored (a game needs five
earlier games per team to be scored). The empty case is now ruled out
first.

### 2026-12-22: Review of the live step, combos and team models
After the three were built, the real tables were searched again and the
nightly workflow was run by hand. It finished in eight minutes: 188
warehouse tests passed and live predictions were saved for 20 upcoming
games (players, totals, margins and win chances).

Checked on the real data and found in order:
- The spread's sign: the margin line and the books' win chance agree on the
  favourite in every game.
- Kalshi and Polymarket are within 2 points of the sportsbooks' chance on
  the eight games that have both.
- No live prediction is for a finished game, every combo equals the sum of
  its parts, and no moneyline has only one side priced.

Tried and not kept: giving the team models home-minus-away differences
instead of both teams' numbers (11 or 5 features instead of 22). The scores
moved by less than the noise, so the models were left alone. What they lack
is games, not a better choice of columns.

Limits found and left as they are:
- A team's last 10 games can reach back into the season before (16 scored
  games so far). The same holds for players. Rosters change over a summer.
- The team baselines give no edge to the home team. The home team has won
  by 1.3 points on average in the scored games.
- 38 players the morning injury report lists as out still get a live
  prediction. That is the chosen rule: predict for everyone, score only
  those who play.
- Every backtest rerun adds files that the warehouse reads and then ignores
  in favour of the newest. Old runs will need clearing out at some point.

One guard added: scikit-learn is held below version 1.10, which changes how
the win model's settings are passed. The nightly run installs its libraries
fresh, so an unpinned upgrade could have broken it unattended.

### 2026-12-23: Problem: one team name stopped the nightly run for a day
The Odds API writes "Los Angeles Clippers"; balldontlie writes "LA
Clippers". Every other team is spelled the same by both. The first Clippers
home game with saved lines was on 2026-12-21, and the name mapping job,
which stops the run when a team name has no id, failed both runs on
2026-12-22. Nothing after it ran: no checks, no warehouse build, no
predictions that morning.

Fix: a short list of team names that differ, used when events are matched to
teams, with a test for the Clippers at home and away.

Second fix, in the workflow: a name that cannot be matched no longer stops
the night. The rest of the run goes on and the run is marked failed at the
end, the same way a failed backfill is. One unmatched name costs the lines
of one game, which is not worth a night of predictions.

What this showed: the manual run the night before passed because that
game's lines had not been loaded yet. A green run proves that night's data,
not the next night's.

### 2026-12-23: Problem: loading more history made the saved backtests stale
One warehouse test checks that every saved baseline prediction equals the
last-10 average in the feature table. After a night that loaded six more
weeks of last season, it failed on 35,657 rows and stopped the build.

The test was right. A player's first games of this season take their "last
10" from last season, and those games had just changed. The saved backtest
predictions were made from the older, thinner history.

For now the test warns instead of failing, so the nightly build and the
live predictions are not blocked while the backfill runs. When the backfill
is done the backtests are rerun and the test goes back to failing the
build. Until then, backtest scores in the warehouse mix two states of
history and should not be quoted.

### 2026-12-23: A blend of the forecasts, and a count model
Two additions aimed at a smaller error on past games.

**A count model** (`poisson_median`). Steals, blocks, threes and turnovers
are small whole numbers. The trees learn a player's average for the stat as
a count, and the forecast is the middle value of a count with that average:
an average of 0.6 blocks gives 0, an average of 1.8 gives 1 or 2.

**A blend** (`blend`). Each forecast is right in a different place. The
blend is a weighted sum of all of them, with the weights learned from how
each did on earlier games. For one backtest block only predictions for
games before that block are used, so the blend never sees a result it is
asked to predict. Weights cannot be negative. A second blend, `blend_mean`,
uses only the forecasts of an average and is the one combos add up. For the
live run the weights come from the saved backtest in the warehouse.

Mean absolute error, 20,318 player games (still provisional: last season is
loaded to mid January and the two before it not at all):

| Stat | Last-10 average | Last-10 median | Best before | Count model | Blend |
|---|---|---|---|---|---|
| Points | 4.59 | 4.65 | 4.48 | 4.50 | 4.46 |
| Rebounds | 1.90 | 1.92 | 1.87 | 1.86 | 1.86 |
| Assists | 1.34 | 1.34 | 1.31 | 1.29 | 1.30 |
| Threes | 0.90 | 0.88 | 0.85 | 0.84 | 0.84 |
| Steals | 0.73 | 0.69 | 0.69 | 0.66 | 0.67 |
| Blocks | 0.51 | 0.44 | 0.44 | 0.42 | 0.42 |
| Turnovers | 0.91 | 0.89 | 0.87 | 0.84 | 0.85 |

"Best before" is the best of the two baselines, Ridge and the two boosting
models. The count model is the best single forecast on six of seven stats,
and it now beats the plain median on steals and blocks, which no model did
before. The blend is best on points and within 0.02 of the best elsewhere.
On the four combos `blend_mean` is best (points + rebounds + assists: 5.85
against 6.02 for the average and 5.86 for Ridge).

Team markets, 779 games: the blend of the total is the first team forecast
clearly better than its baseline (15.46 against 15.81; the 95% range of the
difference is -0.66 to -0.04). Margin and the chance of winning are still
level with their baselines.

### 2026-12-23: Tried and dropped: predicting minutes first
The idea: most of a player's miss is a miss on how long he plays, so
predict minutes, then what he does per minute, and multiply. Two forms were
tried. Minutes times rate scored 4.57 on points against 4.50 for boosting.
Predicted minutes as an extra feature for boosting changed nothing (4.505
against 4.501).

The reason shows in the minutes forecast itself: it misses by 4.7 minutes a
game against 5.0 for the plain last-10 average. What decides minutes on the
night (who starts, a late scratch, a blowout) is not in data that is saved
in the morning. The code was not kept.

### 2026-12-23: How these choices were checked, and what is not yet tested
The blend, the count model and the dropped minutes model were all judged
on the same past games. Every such choice makes the backtest look a little
better than the future will. Two guards:

- Weights and settings are only ever learned from games before the ones
  being predicted.
- The live predictions, saved before each game from 2026-12-22 on, are the
  test nobody has tuned on. Backtest and live results are reported apart.

Left for after the backfill, so they are judged on four seasons and not on
one: steadier form features, settings for boosting, and a home edge and
season rating for the team models.

### 2026-12-23: Fantasy points come from the stat predictions, not a new model
DraftKings and FanDuel points are a fixed sum: so many points per point
scored, rebound, assist and so on. The values sit in a seed table,
`fantasy_scoring`, one row per site and stat. A fantasy prediction is one
model's seven stat predictions, each multiplied by the site's value and
added up (`int_prediction_fantasy`). As with combos, only models that
forecast an average are used, and only when all seven stats are there.

Values used. DraftKings Classic: point 1, made three 0.5, rebound 1.25,
assist 1.5, steal 2, block 2, turnover -0.5, double-double 1.5,
triple-double 3 (a triple-double also earns the double-double bonus).
FanDuel: point 1 (it lists 3, 2 and 1 for the three kinds of basket, which
is the same thing), rebound 1.2, assist 1.5, steal 3, block 3, turnover -1,
no bonuses.

How they were checked: both sites' rules pages refuse automated reads, so
the values were confirmed from search results that quote the FanDuel rules
page and from DraftKings guides (RotoWire, RotoGrinders). They agree with
each other.

Checked by hand on 2026-12-26: the owner read the DraftKings NBA scoring
table. All nine values match the seed, and the double-double and
triple-double count the same five stats the project counts (points,
rebounds, assists, blocks, steals), each bonus at most once per player. The
page does not spell out that a triple-double also earns the double-double
bonus; the project still assumes it does. The owner also read a FanDuel
NBA scoring table by hand the same day: all six values match the seed, and
it lists no double-double or triple-double bonus.

One known gap. The DraftKings bonuses depend on reaching 10 in two or
three stats in one game. A forecast of averages cannot say how likely that
is, so the prediction leaves the bonus out, while the actual score it is
compared with includes it. The cost shows as predictions about 0.1 points
low on DraftKings and level on FanDuel.

First numbers (provisional, 20,318 player games, average score about 22):
DraftKings last-10 baseline 7.65, Ridge 7.46, average-target boosting
7.51, blend 7.43. FanDuel 7.70, 7.50, 7.55, 7.47. No sportsbook line
exists for these, so they are scored against the baseline and the result
only.

### 2026-12-23: The Iceberg feature this project leans on: snapshots
Every Silver load is a MERGE, and Iceberg keeps each load as a snapshot:
the table as it stood after that write. Older snapshots stay readable
("time travel") until they are expired, which this project never does.

Checked on the `game` table from DuckDB, with `iceberg_snapshots(...)` and
`iceberg_scan(..., snapshot_from_id = ...)`: 14 snapshots between
2026-12-20 and 2026-12-23. The first holds 260 games, the eighth 733, the
latest 1,080. All three read back with the same 15 columns.

Why it matters here. The pipeline rewrites history on purpose: a game goes
from upcoming to final, and the backfill adds past seasons under rows that
are already there. When a number in the warehouse moves from one night to
the next, the snapshot from the night before says what the table held
then, so "the data changed" and "the code changed" can be told apart. It
is also the way back if a load ever writes something wrong.

Schema evolution is not claimed: the `game` table has had the same 15
columns since its first snapshot, so there is nothing to show for it yet.

### 2026-12-23: dbt docs and the lineage picture
Every source, seed and model now has a description, and `dbt docs
generate` builds the browsable docs. The docs site's own lineage view
draws 43 tables and 150 tests into one small tangle that does not read as
a picture, so `scripts/lineage_chart.py` draws `docs/lineage.png` from the
same `manifest.json` dbt writes: tests left out, a table one column to the
right of the furthest table it reads. Rerun it after adding a model.

### 2026-12-23: One script writes the results report
`python -m models.run_results --warehouse <file> --out docs/results` reads
the two score tables in the warehouse and writes `results.md` and the
charts: every player market against the last-10 baseline, points against
the sportsbook line on the games that have one, points error by how much
the player plays, game total and margin, and the home win chance with its
calibration chart.

Rules it keeps:

- Only averages, counts and charts are written, so the output can be
  published. A test checks that no player column reaches the report.
- Live and backtest are never mixed: each table and chart is for one mode.
- A model and the thing it is compared with are always scored on the same
  rows. The line comparison uses only rows with a line, and the win chance
  is scored twice: on all games, and on the games with a moneyline next to
  the sportsbooks and the prediction markets.
- The player chart shows error as a percent of the baseline's, because a
  miss of 1 is small for points and large for blocks.

No output was committed with the script. The first saved report is the
four-season one in the entry of 2026-12-24.

### 2026-12-24: Four seasons loaded; these numbers replace the provisional ones
The backfill of seasons 2023, 2024 and 2025 finished (703 game dates
pulled in all). Silver now holds 4,420 games and 152,274 player rows. Both
backtests were rerun on all of it and the report saved to `docs/results/`
(`results.md` and its charts). Every figure marked provisional in the
entries above is replaced by that report; the old entries are left as they
were written.

Backtest, 91,661 player games from 2023-11-09 to 2026-12-22, mean absolute
error:

| | Last-10 baseline | Ridge | Boosting | Count model | Blend |
|---|---|---|---|---|---|
| Points | 4.671 | 4.518 | 4.471 | 4.490 | 4.466 |
| Rebounds | 1.934 | 1.889 | 1.860 | 1.846 | 1.847 |
| Assists | 1.364 | 1.331 | 1.304 | 1.287 | 1.288 |
| Threes | 0.894 | 0.885 | 0.837 | 0.824 | 0.825 |
| Steals | 0.717 | 0.705 | 0.748 | 0.637 | 0.638 |
| Blocks | 0.516 | 0.531 | 0.461 | 0.420 | 0.422 |
| Turnovers | 0.903 | 0.873 | 0.844 | 0.821 | 0.822 |

- The blend beats the last-10 baseline on all seven stats, and the 95%
  range of the difference is clear of zero on each (points: 0.205 lower,
  range 0.192 to 0.220). It is 4% better on points and rebounds and 6% to
  18% better on the low-count stats.
- The median of the last 10, which beat both first models on steals and
  blocks, is now behind the count model and the blend on both (steals
  0.675, blocks 0.442).
- Plain boosting is still worse than the baseline on steals, and the
  squared-error models are worse than it on blocks. The blend gives them
  little weight there.
- Combos and fantasy points (blend on squared error): points + rebounds +
  assists 5.912 against 6.177 for the baseline; DraftKings points 7.543
  against 7.868; FanDuel 7.576 against 7.903. About 4% better on each.
- Points against the sportsbook line, 283 player games with a line: line
  4.68, best model 4.84, baseline 5.12. The models sit between the
  baseline and the line. No model's over or under side wins often enough
  to matter (44% to 53% on about 280 sides).

Team markets, 4,109 games. The first team run had 450 games and nothing
beat the baseline. With four seasons that changed:

- Game total: Ridge 15.08, blend 15.11, baseline 15.83. Ridge is 0.75
  lower, range 0.56 to 0.92.
- Home margin: blend 11.41, Ridge 11.41, baseline 11.75. The blend is 0.35
  lower, range 0.25 to 0.45. Boosting is level with the baseline.
- Home win chance: Brier score 0.215 for the logistic model and the blend
  against 0.225 for the baseline. The logistic model is no longer
  overconfident at the top: where it gave 80% or more (325 games) the home
  team won 84%.
- Only 22 games have a saved line, too few to compare with the sportsbooks
  (Brier 0.206 for the books and 0.209 for the model on those 22).

Live predictions: 5 games scored so far. Too few to read.

Two checks changed with the bigger data:
- `availability_counts_make_sense` allowed at most 15 regular players a
  team. One team late in season 2025 showed 16 to 18: it lost many players
  and gave their replacements real minutes, and a regular stays counted for
  30 days after his last game. The data was right and the limit was a
  guess, so the limit is now 20. Its job is to catch a join that repeats
  players.
- `baseline_prediction_equals_the_feature` is a failure again, for
  backtests. Live rows moved to their own warning,
  `live_baseline_prediction_equals_the_feature`: a live prediction is never
  rewritten, so it keeps the history known when it was made, and the score
  table works the baseline out again from the history known at tip-off.
  They differ when the player played again in between or when older
  seasons were loaded later. 71 rows from the first live night do, because
  that night's later runs failed and past seasons were not loaded yet.

Cost seen: one backtest run is now about 5.1 million saved player
predictions, the player backtest takes about six hours on a laptop, and
the warehouse build takes about 11 minutes and makes a file near 1 GB.

### 2026-12-26: Team models get a longer view of each team
The team models only saw each team's last 10 games. They now also get the
team's season so far (games played, points for and against, average margin)
and the same three averages over its last 30 games, which can reach back
into the season before. Both are built in `int_team_form` with SQL windows
and read from the team's previous game, like every other feature.

Why: ten games is a noisy read of how good a team is. On four seasons
(4,127 games), blend against the run before:

- total points: 15.03, was 15.08 (baseline 15.84)
- home margin: 11.27, was 11.41 (baseline 11.78)
- win chance, Brier score: 0.210, was 0.215 (baseline 0.226)

Tried and left out:
- An Elo rating (one number per team, moved after each game). It was as
  good as the season figures on margin (11.22) but no better once they are
  in, and it has to be worked out game by game in Python, not in SQL.
- Margin in the same setting (home games for the home team, road games for
  the road team). No gain over the plain figures.

On the 40 games with a line the books are still ahead on win chance
(Brier 0.211 against 0.226 for the blend). Forty games is too few to read.

### 2026-12-26: Player models get shorter and longer views of form
Each box score stat had three averages: last 5, last 10 and the season.
Four more are added for every stat: the game just played, the last 3, the
last 20, and every game in the data (which is still there on opening
night, when the season average is empty). All are SQL windows in
`int_player_form`, read from the player's previous game.

Why: tried first on points, on the same folds, before any dbt change.
Boosting went from 4.473 to 4.447 with these four, and the gain came from
both ends (short views alone 4.457, long views alone 4.467). On the full
points backtest (92,002 player games): blend 4.439, was 4.466; boosting
4.443, was 4.471; ridge 4.491, was 4.518; baseline 4.670.

Tried and left out:
- An average that weights recent games more (exponential). Worth about
  0.003 on top, and it is awkward to write as a SQL window.
- The spread of a player's last 10 games. No gain.
- Boosting settings: 400 trees instead of 200, deeper trees, and a slower
  learning rate with more trees. None moved points by more than 0.003, so
  the settings stay as they were.

On the 484 player games with a points line, the line is still ahead: 4.84
against 4.92 for the blend (baseline 5.14).

### 2026-12-26: Prediction market spreads and totals come from The Odds API
The balldontlie trial ended, and with it the free Kalshi and Polymarket
spreads and totals. The exchanges call to The Odds API now asks for
moneyline, spread and total instead of the moneyline alone. The balldontlie
lines step is removed from the lines workflow; the week of files it saved
stays as a small dated sample.

Cost: a paid run goes from 4 credits to 6, before one credit a game for
points props. To stay inside the 500 free credits, one paid run now covers
the games of the next five hours instead of four. Replayed against the tip
times of 2026-12-21 to 2026-12-25 (33 games), four hours made 9 paid runs
and five hours made 6, so credit use stays about where it was (roughly 14 a
day). The credit floor drops from 60 to 40.

Given up: a late game's line can now be saved up to five hours before its
tip instead of four; the average gap in the replay went from 1.4 to 1.7
hours.

Limit: the warehouse stores these spreads and totals, but only the
prediction markets' moneyline is scored against the models so far.

### 2026-12-26: Prediction market spreads and totals are scored
`fct_game_consensus_line` now carries the prediction markets' total and
margin (the middle of Kalshi and Polymarket) next to the sportsbooks', and
`fct_game_prediction_score` compares them with each total and margin
prediction, as it already did for the win chance. The results report shows
them in the team line table with their own game count, because they cover
fewer games than the books.

No game has such a number yet: the first pull that asks for them is on
2026-12-26. One thing to check when they arrive: if a prediction market
lists several totals or spreads for a game, the Silver load keeps one row
per market, which may not be the one closest to even.

Update 2026-12-28. The numbers arrived: both markets list one total and one
spread per game, so nothing has to be picked. Because they cover fewer
games than the books (21 of 45 live games so far), the team line table now
has `mae_same_games` and `line_mae_same_games`: the model's and the books'
error on just the games the prediction markets cover. Compare
`exchange_mae` with those two, not with `mae` and `line_mae`.

### 2026-12-26: Results after the form changes
Both backtests were rerun on four seasons with the new player and team
features, and `docs/results/` was written again. Blend against the
last-10 baseline, 92,002 player games:

| stat | blend | baseline | was |
|---|---|---|---|
| points | 4.439 | 4.670 | 4.466 |
| rebounds | 1.836 | 1.934 | 1.847 |
| assists | 1.281 | 1.364 | 1.288 |
| threes | 0.823 | 0.894 | 0.825 |
| steals | 0.637 | 0.717 | 0.638 |
| blocks | 0.419 | 0.516 | 0.422 |
| turnovers | 0.819 | 0.903 | 0.822 |

The blend also beats the last-10 median on all seven (steals 0.675,
blocks 0.442). Team markets are in the entry above. Against the books the
models are still behind: points 4.92 against the line's 4.84 on 484 player
games; win chance Brier 0.226 against 0.211 on 40 games.

### 2026-12-26: The median of the last 10 is an official second baseline
Decided by the owner. Each of the seven player stats now has two naive
baselines, and a model has to beat both before the project says it adds
anything:

- `baseline_last10`, the average of the player's last 10 games.
- `baseline_median10`, the median of the same 10 games.

Why two. Mean absolute error rewards a forecast of the middle value, so for
stats that are usually 0 or 1 the median is the harder one to beat (see the
2026-12-22 entry: it beat both first models on steals and blocks). On
points and rebounds the average is the harder one. Reporting only the
average would flatter the models on the low-count stats.

Backtest, 92,002 player games:

| stat | last-10 average | last-10 median | blend |
|---|---|---|---|
| points | 4.670 | 4.720 | 4.439 |
| rebounds | 1.934 | 1.946 | 1.836 |
| assists | 1.364 | 1.355 | 1.281 |
| threes | 0.894 | 0.868 | 0.823 |
| steals | 0.717 | 0.675 | 0.637 |
| blocks | 0.516 | 0.442 | 0.419 |
| turnovers | 0.903 | 0.878 | 0.819 |

Nothing new was built for this: the median has been scored in every
backtest since 2026-12-22 and is in every table of the results report. In
those tables the `baseline_mae` column is the average, and the median has
its own rows as `baseline_median10`. Combos, fantasy points and the team
markets keep one baseline each.

### 2026-12-26: The results are also saved as one JSON file
Decided by the owner (it was the last open question). `models.run_results`
now writes `docs/results/results.json` next to `results.md`. It holds the
same tables as the report, as lists of rows: what was scored, player and
team error against the baseline and the line, points by minutes group, win
chance scores and the calibration groups. Numbers are rounded to four
places and gaps are `null`.

Why. A page that shows these results (the owner's portfolio) can read the
numbers from the file instead of having them typed in by hand, so a number
on the page always has a source in this repo.

What it is not. It holds averages and counts only, the same as the report:
no player rows, no lines, no single predictions. A test checks the file
has no player ids. No time of writing is saved in it, so running the
script twice on the same warehouse gives the same file.

### 2026-12-26: Tried and left out: opponent defence by position
Idea: some teams give up more points to guards than to big men, so a
player's forecast could use how the opponent has defended his position.
Each player was put in one of three groups from his listed position (guard,
forward, centre; a "G-F" counts as a guard). Three features were tried for
points, all from the opponent's earlier games only: points per 36 minutes
it allowed to that group over its last 20 games, the same figure minus the
league's rate for the group that season, and its season-to-date figure
minus the league's.

Points backtest on four seasons, 92,002 player games, mean absolute error:

| | Now | Plus position group | Plus defence by position |
|---|---|---|---|
| Ridge | 4.491 | 4.492 | 4.492 |
| Gradient boosting | 4.444 | 4.443 | 4.440 |
| Count model | 4.467 | 4.467 | 4.462 |
| Blend | 4.440 | 4.439 | 4.437 |

The blend improved by 0.003 points, less than a tenth of a percent, and
the position group alone by nothing. That is too little to pay for three
more features, a new intermediate table and their tests, so nothing was
added. A 95% range for the difference was not worked out.

Likely reasons it is weak: three position groups are coarse, the listed
position is a single label per player, and the opponent's overall
defensive rating is already a feature. Finer matchup data (who guards
whom) is not in the source.

### 2026-12-28: The lines window goes from 5 hours to 10
Decided by the owner. A paid lines run now takes every game that tips in
the next 10 hours, not 5. The trigger is unchanged: a run only spends
credits when a game not yet pulled tips within 60 minutes.

Why. The first two nights with the new exchanges call used 57 credits,
twice the estimate, because the tips were spread out and needed five paid
runs. To see what a full month costs, the trigger was replayed against the
real tip times of past seasons (it gave the same five runs, game for game,
as those two nights). Each run costs 6 credits plus 1 a game, and 460 of
the 500 monthly credits can be used before the floor of 40 stops the pulls.

| Window | January (three seasons) | March 2026 | February |
|---|---|---|---|
| 5 hours | 477 to 497 | 479 | 328 to 344 |
| 8 hours | 431 to 467 | 449 | 310 to 326 |
| 10 hours | 423 to 431 | 431 | 298 to 314 |
| 12 hours | 413 to 419 | 425 | 298 to 314 |

At 5 hours a full month runs out two or three days early. At 10 hours it
fits with about 30 credits to spare; 12 hours saves little more.

What it costs. The typical line is still saved about two hours before
tip. The oldest tenth of lines move from about 4 hours before tip to
about 7. The snapshot time is saved with every line, as before.

### 2026-12-28: The win chance table compares on the same games
In the results report, the rows for games with a moneyline scored the live
blend on 40 games and the other models, the sportsbooks and the prediction
markets on 45, because the blend was added on the third live night. Those
rows now use only games that every model forecast, so the Brier scores
next to each other are on the same games (live: blend 0.232, baseline
0.219, sportsbooks 0.226). The backtest rows did not change.

### 2026-12-28: Every Python package is pinned to an exact version
Decided by the owner: a working version of the pipeline should stay
working. Until now the nightly run installed the newest release of each
library that fitted the ranges in `pyproject.toml`, so a new release could
change a prediction or break a run with no change in this repo.

`constraints.txt` now lists all 91 packages with the exact versions that
were being installed on 2026-12-28, and both workflows install with
`pip install -c constraints.txt`. The ranges in `pyproject.toml` stay as
the statement of what the code needs; the constraints file says what is
actually run. All 597 tests pass on the pinned set.

When to update. Not on a timer. Update the pins at the next model change
and backtest rerun, so that any shift in the numbers from new library
versions is seen in the same comparison as the model change and not
mistaken for it. The steps are in the header of `constraints.txt`.

Not pinned: the build tool pip uses to install this repo (setuptools), and
the GitHub-owned actions in the workflows, which follow their major
version tags.

### 2026-12-30: A public per-player predictions page
Decided by the owner. Until now the project published only aggregate
results and said "no prediction page". The owner wants the results to be
usable per player: tonight's line, the model's prediction and how wrong
each has been on that player before.

What was built:
- `fct_player_outlook` in dbt: one row per player, game and stat for games
  with a live prediction. It carries the headline model's prediction (the
  blend), the middle of the books' main points lines, the last-10 average,
  the player's past games against the opponent, and two track records for
  that player and stat: the model's average miss and the line's. Every
  track record is counted from games that started before the game it sits
  next to, and a test fails the build otherwise, so a finished game's row
  still reads as it did before tip-off.
- `models/outlook.py` turns the table into HTML tables. Players the injury
  report lists as out are left off, and so are bench players (under 15
  minutes a game) with no line.
- Timing. Lines are pulled about an hour before the first tip-off but were
  only loaded the next morning, which is fine for scoring and too late for
  a page. The lines workflow now has a second job that runs after a paid
  pull: it loads the new lines and the pregame injury report, rebuilds the
  warehouse and rebuilds the page. The nightly run rebuilds it too, so the
  morning page shows how the night before went.
- Serving. The workflows write the tables to the private bucket. The
  owner's site has a prerendered page with the title, the disclaimer and
  the styling, and a small Worker places the tables inside it on request.
  If the file is more than 36 hours old the page says so.

What the terms allow. The Odds API's terms page (dated 2026-08-31, read
2026-12-30) permits showing its odds, and values worked out from them, on
a website, and forbids offering them as a feed, API or download. So the
lines leave private storage only as part of a rendered page. balldontlie's
terms allow publishing (see 2026-12-20).

What it is not. The page makes no pick: the gap between prediction and
line is shown as a number, with no "over" or "under" label and no ranking
by the size of the gap. A test checks the page's wording. The page says
at the top that it is a personal project, that the projections come from
past box scores and miss things that affect a player's night, that in
testing they were less accurate than the line, and that nothing on it is
betting or financial advice.

Limits: only points has a line; the line is one snapshot and does not
move after the pull; the line's track record per player rests on a handful
of games until more lines are saved; the other six stats show the blend's
prediction, which aims at a player's typical game and so prints whole
numbers for low-count stats.

Given up: the simple rule "only aggregates are ever published".

### 2027-01-01: The predictions page shows averages for the six other stats

Problem: the page printed the blend's prediction for rebounds to
turnovers. The blend aims at a player's typical (middle) game, so most
players showed 0.0 blocks and 1.0 steals, which reads as a mistake.

Choice: `fct_player_outlook` has a second number per row,
`expected_value`, the live forecast of the player's average from
`blend_mean` (var `average_model`). The page shows it for the six stats
without a line. Points keeps the blend: it sits next to a sportsbook
line, and a line is itself a middle value, so the two are the same kind
of number. Scoring is unchanged; only the page reads the new column.

### 2027-01-01: A prediction for a game the player was not part of is not shown

Problem: saved predictions are never deleted. A prediction can outlive
the player's place in the game: he changes team before tip-off, or he is
not in the game's box score at all. Its row in the page table then has no
team. After a team change the table also held the player twice on one
date, in his old team's game and his new one (seen on 2026-12-27). There
were 20 such leftover player games from 2026-12-23 to 2026-12-31.

Fix: `fct_player_outlook` keeps a prediction only if the player still has
a feature row for that game. Two tests guard it: every row has a team,
and no player has two games on one date. The saved prediction files are
untouched, and scoring never counted these rows because it only scores
players who played.

---

## Open (not yet decided)

Nothing is open at the moment.
