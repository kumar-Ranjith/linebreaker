"""The results report: aggregate tables and charts from the scored predictions.

Everything here reads the two score tables the warehouse already builds
(`fct_prediction_score` for players, `fct_game_prediction_score` for teams)
and only ever writes averages, counts and charts. No player rows leave the
warehouse.

Live and backtest predictions are never mixed: every table has a
`prediction_mode` column and every chart is drawn for one mode.
"""

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from models import team
from models.backtest import BASELINE, MEDIAN_BASELINE

# Chart colours: a fixed order, so a model keeps its colour on every chart.
BLUE, ORANGE, GREY = "#257de0", "#f47230", "#8a8a8a"
INK, QUIET = "#191919", "#666666"

# Player minutes groups, by the average of the last 10 games before the game.
MINUTES_EDGES = [0, 15, 25, 32, 49]
MINUTES_LABELS = ["under 15", "15 to 25", "25 to 32", "32 and up"]

PLAYER_MARKET_ORDER = [
    "player_points",
    "player_rebounds",
    "player_assists",
    "player_threes",
    "player_steals",
    "player_blocks",
    "player_turnovers",
    "player_points_rebounds_assists",
    "player_points_rebounds",
    "player_points_assists",
    "player_rebounds_assists",
    "player_fantasy_draftkings",
    "player_fantasy_fanduel",
]


def short_market(market_key: str) -> str:
    """`player_points_rebounds` -> `points + rebounds`, for chart labels."""
    name = market_key.removeprefix("player_")
    if name.startswith("fantasy_"):
        return name.replace("fantasy_", "fantasy, ")
    return name.replace("_", " + ")


# --- Reading the warehouse ------------------------------------------------------------


def load_player_scores(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """One row per scored player prediction, with the game date and the
    player's recent minutes."""
    return con.execute(
        """
        select s.prediction_mode, s.market_key, s.model_name as model,
               s.player_id, s.game_id, g.game_date,
               s.predicted_value, s.actual_value, s.baseline_value, s.line_value,
               f.minutes_avg_last10
        from marts.fct_prediction_score as s
        join marts.dim_game as g on s.game_id = g.game_id
        left join features.fct_player_features as f
            on s.player_id = f.player_id and s.game_id = f.game_id
        """
    ).df()


def load_team_scores(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """One row per scored team prediction, with the game date."""
    return con.execute(
        """
        select s.prediction_mode, s.market_key, s.model_name as model,
               s.game_id, g.game_date,
               s.predicted_value, s.actual_value, s.baseline_value,
               s.line_value, s.exchange_value
        from marts.fct_game_prediction_score as s
        join marts.dim_game as g on s.game_id = g.game_id
        """
    ).df()


# --- Tables ---------------------------------------------------------------------------


def coverage(scores: pd.DataFrame) -> pd.DataFrame:
    """How much was scored, and over which dates, per mode."""
    columns = ["prediction_mode", "games", "predictions", "first_date", "last_date"]
    if scores.empty:
        return pd.DataFrame(columns=columns)
    table = scores.groupby("prediction_mode").agg(
        games=("game_id", "nunique"),
        predictions=("game_id", "size"),
        first_date=("game_date", "min"),
        last_date=("game_date", "max"),
    )
    return table.reset_index()[columns]


def error_against_baseline(scores: pd.DataFrame) -> pd.DataFrame:
    """Mean absolute error per mode, market and model, next to the last-10
    baseline on the same rows. `difference_pct` below zero means the model
    misses by less than the baseline."""
    columns = [
        "prediction_mode",
        "market_key",
        "model",
        "predictions",
        "mae",
        "baseline_mae",
        "difference_pct",
    ]
    rows = scores[scores["baseline_value"].notna()]
    if rows.empty:
        return pd.DataFrame(columns=columns)
    rows = rows.assign(
        abs_error=(rows["predicted_value"] - rows["actual_value"]).abs(),
        baseline_abs_error=(rows["baseline_value"] - rows["actual_value"]).abs(),
    )
    table = rows.groupby(["prediction_mode", "market_key", "model"]).agg(
        predictions=("abs_error", "size"),
        mae=("abs_error", "mean"),
        baseline_mae=("baseline_abs_error", "mean"),
    )
    table["difference_pct"] = 100 * (table["mae"] / table["baseline_mae"] - 1)
    return table.reset_index()[columns]


def _mean_abs_error(rows: pd.DataFrame, column: str) -> float:
    """Average miss of one column against the actual value; empty gives NaN."""
    if not len(rows):
        return np.nan
    return (rows[column] - rows["actual_value"]).abs().mean()


def error_against_line(scores: pd.DataFrame) -> pd.DataFrame:
    """Only the rows that have a line: the model, the line and the baseline
    on the same games. `side_hit_rate` is how often the model was on the
    right side of the line when the two disagreed; a coin scores 0.5.

    For team markets four more columns: `exchange_games`, how many of those
    games also have a prediction market number, and `exchange_mae`, that
    number's error on them. It covers fewer games than `mae` and `line_mae`,
    so `mae_same_games` and `line_mae_same_games` give the model's and the
    books' error on those games only: compare `exchange_mae` with these."""
    columns = [
        "prediction_mode",
        "market_key",
        "model",
        "predictions",
        "mae",
        "line_mae",
        "baseline_mae",
        "sides_taken",
        "side_hit_rate",
    ]
    with_exchange = "exchange_value" in scores.columns
    if with_exchange:
        columns = [
            *columns,
            "exchange_games",
            "exchange_mae",
            "mae_same_games",
            "line_mae_same_games",
        ]
    rows = scores[scores["line_value"].notna()]
    out = []
    for (mode, market, model), group in rows.groupby(["prediction_mode", "market_key", "model"]):
        extra = {}
        if with_exchange:
            both = group[group["exchange_value"].notna()]
            extra = {
                "exchange_games": len(both),
                "exchange_mae": _mean_abs_error(both, "exchange_value"),
                "mae_same_games": _mean_abs_error(both, "predicted_value"),
                "line_mae_same_games": _mean_abs_error(both, "line_value"),
            }
        took_over = group["predicted_value"] > group["line_value"]
        went_over = group["actual_value"] > group["line_value"]
        decided = (group["predicted_value"] != group["line_value"]) & (
            group["actual_value"] != group["line_value"]
        )
        out.append(
            {
                "prediction_mode": mode,
                "market_key": market,
                "model": model,
                "predictions": len(group),
                "mae": (group["predicted_value"] - group["actual_value"]).abs().mean(),
                "line_mae": (group["line_value"] - group["actual_value"]).abs().mean(),
                "baseline_mae": (group["baseline_value"] - group["actual_value"]).abs().mean(),
                "sides_taken": int(decided.sum()),
                "side_hit_rate": (took_over == went_over)[decided].mean()
                if decided.any()
                else np.nan,
                **extra,
            }
        )
    return pd.DataFrame(out, columns=columns)


def error_by_minutes(scores: pd.DataFrame, market_key: str = "player_points") -> pd.DataFrame:
    """Error for one market split by how much the player has been playing.
    Starters are easier to forecast per minute but have more to miss by."""
    columns = ["prediction_mode", "minutes_group", "model", "predictions", "mae", "baseline_mae"]
    rows = scores[
        (scores["market_key"] == market_key)
        & scores["minutes_avg_last10"].notna()
        & scores["baseline_value"].notna()
    ]
    if rows.empty:
        return pd.DataFrame(columns=columns)
    rows = rows.assign(
        minutes_group=pd.cut(
            rows["minutes_avg_last10"], MINUTES_EDGES, labels=MINUTES_LABELS, right=False
        ),
        abs_error=(rows["predicted_value"] - rows["actual_value"]).abs(),
        baseline_abs_error=(rows["baseline_value"] - rows["actual_value"]).abs(),
    )
    table = rows.groupby(["prediction_mode", "minutes_group", "model"], observed=True).agg(
        predictions=("abs_error", "size"),
        mae=("abs_error", "mean"),
        baseline_mae=("baseline_abs_error", "mean"),
    )
    return table.reset_index()[columns]


def win_probability(team_scores: pd.DataFrame) -> pd.DataFrame:
    """Brier score and log loss for the home team's chance of winning.

    The first rows per mode cover every scored game. The rows marked
    `games with a moneyline` cover only games that have one and that every
    model forecast, so the models and the sportsbooks are compared on the
    same games. (A model added later, such as the live blend, has fewer
    games than the rest.) The prediction markets cover fewer games still;
    their row shows its own count.
    """
    columns = ["prediction_mode", "games_covered", "source", "games", "brier", "log_loss"]
    rows = team_scores[team_scores["market_key"] == "h2h"]
    out = []
    for mode, in_mode in rows.groupby("prediction_mode"):
        for model, group in in_mode.groupby("model"):
            out.append((mode, "all", model, group["predicted_value"], group["actual_value"]))
        with_line = in_mode[in_mode["line_value"].notna()]
        # Keep only the games every model forecast.
        models_per_game = with_line.groupby("game_id")["model"].nunique()
        shared = models_per_game[models_per_game == with_line["model"].nunique()].index
        with_line = with_line[with_line["game_id"].isin(shared)]
        if with_line.empty:
            continue
        for model, group in with_line.groupby("model"):
            out.append(
                (
                    mode,
                    "games with a moneyline",
                    model,
                    group["predicted_value"],
                    group["actual_value"],
                )
            )
        one = with_line[with_line["model"] == with_line["model"].iloc[0]]
        out.append(
            (mode, "games with a moneyline", "sportsbooks", one["line_value"], one["actual_value"])
        )
        both = one[one["exchange_value"].notna()]
        if not both.empty:
            out.append(
                (
                    mode,
                    "games with a moneyline",
                    "prediction_markets",
                    both["exchange_value"],
                    both["actual_value"],
                )
            )
    return pd.DataFrame(
        [
            {
                "prediction_mode": mode,
                "games_covered": covered,
                "source": source,
                "games": len(p),
                "brier": team.brier(p, y),
                "log_loss": team.log_loss(p, y),
            }
            for mode, covered, source, p, y in out
        ],
        columns=columns,
    )


def calibration(team_scores: pd.DataFrame, mode: str, bins: int = 5) -> pd.DataFrame:
    """Chance given to the home team against how often it won, for one mode."""
    rows = team_scores[
        (team_scores["market_key"] == "h2h") & (team_scores["prediction_mode"] == mode)
    ]
    return team.calibration_table(rows, bins=bins)


# --- Charts ---------------------------------------------------------------------------


def _axes(figsize):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=figsize)
    for side in ("top", "right"):
        axis.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        axis.spines[side].set_color("#cccccc")
    axis.tick_params(colors=QUIET, length=0)
    return plt, figure, axis


def _save(plt, figure, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.tight_layout()
    figure.savefig(path, dpi=150)
    plt.close(figure)
    return path


def plot_error_against_baseline(table: pd.DataFrame, mode: str, path: Path) -> Path | None:
    """One row per market: how far Ridge and the blend sit below (better) or
    above (worse) the last-10 baseline, in percent. Percent, because a miss
    of 1 means something different for points than for blocks."""
    rows = table[table["prediction_mode"] == mode]
    # The blend is saved as `blend` for single stats and `blend_mean` for
    # markets that are sums; both are "the blend" here.
    series = {"Ridge": ["ridge"], "Blend of the models": ["blend", "blend_mean"]}
    markets = [m for m in PLAYER_MARKET_ORDER if m in set(rows["market_key"])]
    if not markets:
        return None
    plt, figure, axis = _axes((8, 0.42 * len(markets) + 1.8))
    height = 0.36
    for offset, (label, names), colour in zip(
        (-0.5, 0.5), series.items(), (BLUE, ORANGE), strict=True
    ):
        values = []
        for market in markets:
            value = np.nan
            for name in names:
                hit = rows[(rows["market_key"] == market) & (rows["model"] == name)]
                if not hit.empty:
                    value = hit["difference_pct"].iloc[0]
                    break
            values.append(value)
        positions = np.arange(len(markets)) + offset * (height + 0.04)
        axis.barh(positions, values, height=height, color=colour, label=label)
    axis.axvline(0, color=INK, linewidth=1)
    axis.set_yticks(np.arange(len(markets)), [short_market(m) for m in markets], color=INK)
    axis.invert_yaxis()
    axis.set_xlabel("Error against the last-10 baseline, percent (below 0 is better)", color=QUIET)
    axis.grid(axis="x", color="#eeeeee")
    axis.set_axisbelow(True)
    axis.set_title(
        f"Player markets, {mode}: model error next to the baseline", color=INK, loc="left"
    )
    axis.legend(frameon=False, labelcolor=INK, loc="upper left")
    return _save(plt, figure, path)


def plot_error_against_line(
    table: pd.DataFrame, mode: str, path: Path, market_key: str = "player_points"
) -> Path | None:
    """For one market on the games that have a line: the line's own error,
    the baseline's and each model's, as bars from zero."""
    rows = table[(table["prediction_mode"] == mode) & (table["market_key"] == market_key)]
    rows = rows[rows["model"] != BASELINE].sort_values("mae")
    if rows.empty:
        return None
    labels = ["sportsbook line", "last-10 baseline", *rows["model"]]
    values = [rows["line_mae"].iloc[0], rows["baseline_mae"].iloc[0], *rows["mae"]]
    # Both baselines are grey: the plain average and the median of the last 10.
    colours = [ORANGE, GREY, *[GREY if m.startswith("baseline") else BLUE for m in rows["model"]]]
    plt, figure, axis = _axes((8, 0.45 * len(labels) + 1.6))
    bars = axis.barh(labels, values, height=0.6, color=colours)
    axis.bar_label(bars, fmt="%.2f", padding=4, color=INK)
    axis.invert_yaxis()
    axis.set_xlim(0, max(values) * 1.12)
    axis.tick_params(axis="y", labelcolor=INK)
    axis.set_xlabel("Mean absolute error (lower is better)", color=QUIET)
    games = int(rows["predictions"].iloc[0])
    axis.set_title(
        f"{short_market(market_key).capitalize()}, {mode}: {games:,} player games with a line",
        color=INK,
        loc="left",
    )
    return _save(plt, figure, path)


def plot_error_by_minutes(table: pd.DataFrame, mode: str, path: Path) -> Path | None:
    """Points error by minutes group: the baseline next to the blend."""
    rows = table[(table["prediction_mode"] == mode) & (table["model"] == "blend")]
    if rows.empty:
        return None
    rows = rows.set_index("minutes_group").reindex(MINUTES_LABELS).dropna(subset=["mae"])
    plt, figure, axis = _axes((7, 4))
    positions = np.arange(len(rows))
    width = 0.36
    axis.bar(
        positions - width / 2 - 0.02,
        rows["baseline_mae"],
        width,
        color=GREY,
        label="Last-10 baseline",
    )
    axis.bar(
        positions + width / 2 + 0.02, rows["mae"], width, color=BLUE, label="Blend of the models"
    )
    axis.set_xticks(
        positions,
        [
            f"{label}\n{int(n):,} games"
            for label, n in zip(rows.index, rows["predictions"], strict=True)
        ],
        color=INK,
    )
    axis.set_xlabel("Average minutes over the player's last 10 games", color=QUIET)
    axis.set_ylabel("Mean absolute error, points", color=QUIET)
    axis.grid(axis="y", color="#eeeeee")
    axis.set_axisbelow(True)
    axis.set_title(f"Points, {mode}: error by how much the player plays", color=INK, loc="left")
    axis.legend(frameon=False, labelcolor=INK, loc="upper left")
    return _save(plt, figure, path)


# --- The written report ---------------------------------------------------------------


def markdown_table(table: pd.DataFrame, decimals: int = 3) -> str:
    """A pandas table as Markdown, with numbers rounded."""
    if table.empty:
        return "_No rows yet._\n"

    def cell(value) -> str:
        if isinstance(value, float | np.floating):
            return "" if np.isnan(value) else f"{value:.{decimals}f}"
        if isinstance(value, int | np.integer):
            return f"{value:,}"
        if isinstance(value, pd.Timestamp):
            return value.date().isoformat()
        return str(value)

    lines = ["| " + " | ".join(table.columns) + " |", "|" + "---|" * len(table.columns)]
    for row in table.itertuples(index=False):
        lines.append("| " + " | ".join(cell(value) for value in row) + " |")
    return "\n".join(lines) + "\n"


def table_records(table: pd.DataFrame, decimals: int = 4) -> list[dict]:
    """A table as a list of plain rows for JSON: numbers rounded, dates as
    text, gaps as null."""

    def plain(value):
        if value is None or value is pd.NaT:
            return None
        if isinstance(value, float | np.floating):
            return None if np.isnan(value) else round(float(value), decimals)
        if isinstance(value, int | np.integer):
            return int(value)
        if hasattr(value, "isoformat"):
            return value.isoformat()[:10]
        return str(value)

    return [
        {column: plain(value) for column, value in zip(table.columns, row, strict=True)}
        for row in table.itertuples(index=False)
    ]


def summary(tables: dict[str, pd.DataFrame], calibrations: dict[str, pd.DataFrame]) -> dict:
    """The report's tables as one JSON-ready dictionary, for a page that
    draws its own charts. The same averages and counts as `results.md`,
    nothing more. No timestamp is written, so a rerun on the same warehouse
    gives the same file."""
    return {
        "written_by": "python -m models.run_results",
        "notes": [
            "Averages and counts only.",
            "Backtest and live predictions are reported apart.",
            "A sportsbook line is a snapshot from before tip-off, not the closing line.",
            f"Two naive baselines: {BASELINE} (average of the last 10 games, the "
            f"baseline_mae columns) and {MEDIAN_BASELINE} (their median, listed as a model).",
        ],
        "baselines": [BASELINE, MEDIAN_BASELINE],
        **{name: table_records(table) for name, table in tables.items()},
        "win_probability_calibration": {
            mode: table_records(table) for mode, table in calibrations.items()
        },
    }


def write_report(con: duckdb.DuckDBPyConnection, out_dir: Path) -> list[Path]:
    """Build every table and chart and write them under `out_dir`."""
    out_dir = Path(out_dir)
    players = load_player_scores(con)
    teams = load_team_scores(con)

    against_baseline = error_against_baseline(players)
    against_line = error_against_line(players)
    by_minutes = error_by_minutes(players)
    team_markets = teams[teams["market_key"].isin(["totals", "spreads"])]
    team_baseline = error_against_baseline(team_markets)
    team_line = error_against_line(team_markets)
    chances = win_probability(teams)

    written = []
    calibrations = {}
    sections = [
        "# Results\n",
        "Written by `python -m models.run_results`. Averages and counts only. "
        "The same tables are in `results.json`.\n",
        "Backtest and live predictions are reported apart. A backtest row was "
        "predicted by a model trained only on earlier games; a live row was "
        "saved before tip-off.\n",
        "The sportsbook line is a snapshot from up to a few hours before "
        "tip-off, not the closing line. Lines are saved for game markets and "
        "player points only.\n",
        "## What was scored\n",
        "Players:\n",
        markdown_table(coverage(players)),
        "Teams:\n",
        markdown_table(coverage(teams)),
    ]
    for mode in ("backtest", "live"):
        sections.append(f"## {mode.capitalize()}\n")
        for name, plot, table in [
            ("player_error", plot_error_against_baseline, against_baseline),
            ("points_against_line", plot_error_against_line, against_line),
            ("points_by_minutes", plot_error_by_minutes, by_minutes),
        ]:
            path = plot(table, mode, out_dir / f"{name}_{mode}.png")
            if path:
                written.append(path)
                sections.append(f"![{name.replace('_', ' ')}, {mode}]({path.name})\n")
        table = calibration(teams, mode)
        calibrations[mode] = table
        if not table.empty:
            path = out_dir / f"win_probability_calibration_{mode}.png"
            team.plot_calibration(table, str(path), title=f"Home win probability, {mode}")
            written.append(path)
            sections.append(f"![win probability calibration, {mode}]({path.name})\n")
        for title, table in [
            ("Player markets against the baseline", against_baseline),
            ("Player markets against the line", against_line),
            ("Points by minutes group", by_minutes),
            ("Game total and margin against the baseline", team_baseline),
            ("Game total and margin against the line", team_line),
            ("Home win probability", chances),
        ]:
            rows = table[table["prediction_mode"] == mode].drop(columns="prediction_mode")
            sections.append(f"### {title}\n")
            sections.append(markdown_table(rows))

    report = out_dir / "results.md"
    out_dir.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(sections))
    written.append(report)

    tables = {
        "player_coverage": coverage(players),
        "team_coverage": coverage(teams),
        "player_error_against_baseline": against_baseline,
        "player_error_against_line": against_line,
        "points_by_minutes": by_minutes,
        "team_error_against_baseline": team_baseline,
        "team_error_against_line": team_line,
        "win_probability": chances,
    }
    summary_file = out_dir / "results.json"
    summary_file.write_text(json.dumps(summary(tables, calibrations), indent=1) + "\n")
    written.append(summary_file)
    return written
