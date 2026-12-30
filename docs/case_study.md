# LineBreaker: case study

**Draft, 2026-12-28.** The pipeline and the backtest numbers are real. The
comparison with sportsbooks rests on very few games so far and will be
rewritten when more lines have been saved. Every number here comes from
[`results/results.md`](results/results.md).

## The question

How close can a model built on public NBA box score stats get to sportsbook
lines, and where does it beat or lose to a naive guess?

I wanted an answer I could trust, so the project had three rules from the
start:

- Every prediction is saved before tip-off with a timestamp and is never
  edited afterwards.
- Every prediction is scored against the actual result, a naive baseline
  and, where one was saved, the sportsbook line.
- The results are published whichever side wins.

It is not a betting tool. There are no picks and no profit claims. Since
2026-12-30 a [predictions page](https://ranjith-kumar.com/projects/linebreaker/predictions/)
shows each night's player projections next to the line, as plain numbers,
with how far each has missed on that player before.

## What was built

![Architecture](architecture.png)

Everything runs in the cloud on a schedule, with no laptop involved.

| Step | Tool | What it does |
|---|---|---|
| Collect | Python, GitHub Actions | Pulls player stats, schedules and injuries from balldontlie each night, and game lines and player points lines from The Odds API shortly before tip-off. Raw files are saved unchanged in a private repo |
| Clean | PySpark, Apache Iceberg | Turns raw JSON into typed tables with one row per key, stored in private object storage. Reruns add no rows |
| Model the data | dbt, DuckDB | Builds a star schema, the model features and the scores. 211 tests run every night |
| Predict | scikit-learn | Ridge regression, gradient boosting, a count model and a blend of them, for seven player stats, four combos, fantasy points and three team markets |
| Score | dbt | The next night's build compares each saved prediction with the result, the baselines and the line. A test fails the build if any live prediction's timestamp is not before that game's tip-off |
| Keep it running | Cloudflare Worker, GitHub issues | GitHub's own scheduler made 1 of about 15 planned starts on its first evening and a game's lines were missed, so a small Worker now starts each run on time. A failed or missing run opens an issue |

The data: four seasons, about 4,450 games and 153,000 player rows. Stats
come from one small paid subscription; lines come from a free plan.

## One schema decision: line facts are keyed by market

Sportsbooks offer many markets (points, rebounds, totals, spreads and so
on), and the set I collected changed twice during the build. A one-week
trial of a paid odds feed covered most player markets; I did not keep it,
so lines now come from a free plan with game markets and player points
only. Then the prediction markets Kalshi and Polymarket were added.
A table per market, or a column per market, would have meant new tables and
new pipeline code each time.

So the two line facts carry a `market_key` that points at a small
`dim_market` table. Adding a market is one new row there and one key in the
pull settings. Through both changes, and again when the prediction
markets' spreads and totals were added, no table changed shape: they are
rows in `dim_book` and more rows in the same facts.

The cost is that a line fact cannot be read without knowing which market a
row is for, so a dbt test checks every `market_key` against the allowed
list and every line row against a game.

## One data problem: a team name stopped the pipeline for a day

The two sources name things differently. The Odds API gives names;
everything else uses balldontlie ids. A mapping step connects them, and I
made it strict on purpose: no fuzzy matching, because a near-miss would
attach one player's line to another player's stats without any error.

On 2026-12-22 both nightly runs failed. The Odds API writes "Los Angeles
Clippers" and balldontlie writes "LA Clippers". Every other team is spelled
the same by both, so the mismatch only appeared with the first Clippers
home game that had saved lines. The mapping step stopped the run, and
nothing after it ran: no checks, no warehouse, no predictions that morning.

Two fixes:

1. A short list of team names that differ, with a test for the Clippers at
   home and away.
2. A name that cannot be matched no longer stops the night. The run carries
   on and is marked failed at the end. One unmatched name costs one game's
   lines, which is not worth a night of predictions.

What I took from it: the manual run the night before was green because
that game's lines had not been loaded yet. A green run proves that night's
data, not the next night's. A failed run now opens an issue, so the next
one of these is seen the same morning.

## Results so far

All models are tested by walking forward: trained only on earlier games,
then scored on the next two weeks, then trained again.

**In the backtest, the models beat the baselines on every market.**
92,002 player games and 4,127 team games, mean absolute error:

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

The gain is real but modest: about 5 to 7% better than the stronger of
the two baselines on every player stat. Two baselines are reported because
the plain average is an easy target for stats that are usually 0 or 1: the
median beat my first models on steals and blocks, which is how I found
that out.

The team baselines are built the same way, from each team's last 10 games:
the two scoring averages added up for the total, the difference in average
winning margin for the margin, and for the win chance the home team's win
rate set against the away team's, kept between 5% and 95%.

Combos and fantasy points are not separate models. They are added up from
the stat predictions and scored on their own:

| Derived market | Last-10 average | Blend |
|---|---|---|
| Points + rebounds + assists | 6.177 | 5.872 |
| Points + rebounds | 5.660 | 5.403 |
| Points + assists | 5.158 | 4.920 |
| Rebounds + assists | 2.672 | 2.561 |
| DraftKings fantasy points | 7.868 | 7.491 |
| FanDuel fantasy points | 7.903 | 7.523 |

![Player markets against the baseline](results/player_error_backtest.png)

### Live predictions and the sportsbooks, as of 2026-12-27

Lines have only been saved since 2026-12-20 and live predictions since
2026-12-21, so this section is small on purpose. It uses live predictions
only, because only they were saved before the games were played. (The
report also scores backtest predictions against the lines saved from
2026-12-20 to 2026-12-23. On those 484 player games the line misses points
by 4.84, the blend by 4.92 and the last-10 average by 5.14: the same
order as the live rows below.)

45 games were scored and all 45 have a line. The blend was added on the
third night, so its rows cover 40 of them, and each row below compares
everything on the blend's games:

| Comparison | Rows | Blend | Naive baseline | Sportsbooks |
|---|---|---|---|---|
| Player points, mean absolute error | 888 player games | 4.32 | 4.46 | |
| Player points where a line was saved | 510 player games | 5.10 | 5.22 | 5.05 |
| Game total | 40 games | 13.95 | 15.82 | 13.30 |
| Home margin | 40 games | 13.16 | 13.19 | 13.50 |
| Home win chance, Brier score | 40 games | 0.232 | 0.219 | 0.226 |

Read row by row: on points the blend beats the baseline and is just behind
the line. On the total it beats the baseline and is behind the books. On
the margin it is ahead of the books, 13.16 against 13.50. On win chance it
is behind both the books and the baseline. None of these gaps, the
favourable one included, is more than noise on 40 games. The saved line is
also a snapshot from before tip-off, not the closing line, which is a
harder target still.

**Prediction markets.** Kalshi and Polymarket are scored as a second
reference next to the sportsbooks. Their win chance has been saved since
2026-12-21 and their totals and spreads since 2026-12-26. On the 21 live
games that have all three numbers, the blend, the books and the prediction
markets miss the total by 10.8, 10.9 and 11.0 points and the margin by 9.6,
9.9 and 9.9. Those are the same within any honest margin of error; the
comparison is built and ready for when the sample is not this small.

## Limits

- Lines cover game markets and player points only, from a free plan. The
  other six stats have no sportsbook comparison.
- The one-week trial of the paid odds feed (41 games, 2026-12-20 to
  2026-12-26) did save over/under lines for rebounds, assists, threes and
  the combos. Those files are kept but have not been loaded or scored: one
  week is too few games to compare on, and the feed stopped when the trial
  did.
- The line is a pregame snapshot, not the closing line.
- Fantasy point predictions leave out the DraftKings double-double bonus
  and run about 0.1 points low for it.
- The comparison with sportsbooks will only mean something after a few
  hundred games with a line.

## What comes next

- Let lines and live predictions build up through the season, then rewrite
  the results section with a sample large enough to trust.
- Keep scoring Kalshi and Polymarket next to the sportsbooks as their
  totals and spreads build up.
- Two model ideas were tried and left out because they did not improve
  points: predicting minutes first, and how each opponent defends each
  position. Finer matchup data (who guards whom) is not in the source.
- My guess is that the next gain is in timing, not in another feature. The
  injury report is already pulled, but the predictions are made many hours
  before tip-off; one made closer to the game would see who is ruled out
  late.
