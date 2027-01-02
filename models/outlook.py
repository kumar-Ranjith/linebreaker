"""The per-player page: tonight's predictions next to the line, and last night's scored.

Reads `marts.fct_player_outlook` from the warehouse and writes one HTML page.
For each upcoming game it lists the players expected to play with the
sportsbook points line (where one was saved), the model's prediction, the gap
between the two, recent form, past games against the opponent, and how far
the model and the line have missed on that player before. For the most recent
finished night it shows the same numbers next to what happened.

The page shows numbers only. It makes no pick: there is no "over" or "under"
label and no ranking by the size of the gap.
"""

from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

import duckdb
import pandas as pd

POINTS = "player_points"
# Column heading for each of the other six stats, in page order.
OTHER_STATS = {
    "player_rebounds": "REB",
    "player_assists": "AST",
    "player_threes": "3PM",
    "player_steals": "STL",
    "player_blocks": "BLK",
    "player_turnovers": "TOV",
}
# A player with no line is listed only if he has averaged this many minutes.
MIN_MINUTES = 15.0
EASTERN = ZoneInfo("America/New_York")

DISCLAIMER = (
    "LineBreaker is a personal data project. These are statistical projections built "
    "from past box scores. They do not account for everything that affects a player's "
    "night, and in testing they have been less accurate than sportsbook lines. Nothing "
    "here is betting or financial advice. Lines are snapshots taken before tip-off and "
    "may be out of date."
)


def load(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Rows for every upcoming game and for the latest finished game date."""
    con.execute("set timezone = 'UTC'")
    return con.execute(
        """
        select *
        from marts.fct_player_outlook
        where not is_final
           or game_date = (
               select max(game_date) from marts.fct_player_outlook where is_final
           )
        """
    ).df()


def players(rows: pd.DataFrame) -> pd.DataFrame:
    """One row per player and game, with the points columns and each other stat beside them.

    Left out: players the injury report lists as out, players of a finished
    game who did not play, and deep bench players with no line.
    """
    if rows.empty:
        return rows
    points = rows[rows["market_key"] == POINTS].copy()
    keys = ["player_id", "game_id"]
    for market, label in OTHER_STATS.items():
        # The forecast of his average, not of his typical game: for a stat
        # such as blocks the typical game is 0 for most players.
        other = rows.loc[rows["market_key"] == market, keys + ["expected_value", "actual_value"]]
        other = other.rename(
            columns={"expected_value": f"{label}_predicted", "actual_value": f"{label}_actual"}
        )
        points = points.merge(other, on=keys, how="left")

    played = points["actual_value"].notna()
    regular = (points["minutes_avg_last10"] >= MIN_MINUTES) | points["line_value"].notna()
    keep = regular & (
        (points["is_final"] & played) | (~points["is_final"] & ~points["is_listed_out"])
    )
    return points[keep].sort_values(
        ["game_date", "tip_time_utc", "game_id", "team", "minutes_avg_last10"],
        ascending=[True, True, True, True, False],
    )


def night_summary(night: pd.DataFrame) -> dict | None:
    """Average miss of the model and of the line on the players who had a line."""
    with_line = night[night["line_value"].notna() & night["actual_value"].notna()]
    if with_line.empty:
        return None
    return {
        "players": len(with_line),
        "model_avg_miss": float(with_line["abs_error"].mean()),
        "line_avg_miss": float(with_line["line_abs_error"].mean()),
    }


def _number(value, decimals: int = 1, signed: bool = False) -> str:
    if value is None or pd.isna(value):
        return '<span class="none">-</span>'
    return f"{value:+.{decimals}f}" if signed else f"{value:.{decimals}f}"


def _with_count(value, count, decimals: int = 1) -> str:
    """A number with the count of games behind it, so a thin sample is visible."""
    if not count or value is None or pd.isna(value):
        return '<span class="none">-</span>'
    return f'{value:.{decimals}f} <span class="count">({int(count)})</span>'


def _matchup(row) -> str:
    home = row["team"] if row["is_home"] else row["opponent"]
    away = row["opponent"] if row["is_home"] else row["team"]
    return f"{away} at {home}"


def _tip(row) -> str:
    tip = row["tip_time_utc"]
    if tip is None or pd.isna(tip):
        return ""
    return pd.Timestamp(tip).tz_convert(EASTERN).strftime("%-I:%M %p ET")


def _status(row) -> str:
    status = row["injury_status"]
    if status is None or pd.isna(status) or status == "Available":
        return ""
    return f' <span class="status">{escape(str(status))}</span>'


def _upcoming_table(game: pd.DataFrame) -> str:
    head = (
        "<tr><th>Player</th><th>Line</th><th>Prediction</th><th>Gap</th><th>Last 10</th>"
        "<th>vs opponent</th><th>Model's past miss</th><th>Line's past miss</th>"
        + "".join(f"<th>{label}</th>" for label in OTHER_STATS.values())
        + "</tr>"
    )
    body = []
    for _, row in game.iterrows():
        body.append(
            "<tr>"
            f'<td class="name">{escape(str(row["player_name"]))} '
            f'<span class="count">{escape(str(row["team"]))}</span>{_status(row)}</td>'
            f"<td>{_number(row['line_value'])}</td>"
            f"<td><strong>{_number(row['predicted_value'])}</strong></td>"
            f"<td>{_number(row['prediction_minus_line'], signed=True)}</td>"
            f"<td>{_number(row['avg_last10'])}</td>"
            f"<td>{_with_count(row['opponent_avg'], row['opponent_games'])}</td>"
            f"<td>{_with_count(row['model_avg_miss'], row['model_games'])}</td>"
            f"<td>{_with_count(row['line_avg_miss'], row['line_games'])}</td>"
            + "".join(
                f"<td>{_number(row[f'{label}_predicted'])}</td>" for label in OTHER_STATS.values()
            )
            + "</tr>"
        )
    return f"<table><thead>{head}</thead><tbody>{''.join(body)}</tbody></table>"


def _final_table(game: pd.DataFrame) -> str:
    head = (
        "<tr><th>Player</th><th>Line</th><th>Prediction</th><th>Actual</th>"
        "<th>Model's miss</th><th>Line's miss</th>"
        + "".join(f"<th>{label}</th>" for label in OTHER_STATS.values())
        + "</tr>"
    )
    body = []
    for _, row in game.iterrows():
        others = "".join(
            f"<td>{_number(row[f'{label}_predicted'])} "
            f'<span class="count">/ {_number(row[f"{label}_actual"], 0)}</span></td>'
            for label in OTHER_STATS.values()
        )
        body.append(
            "<tr>"
            f'<td class="name">{escape(str(row["player_name"]))} '
            f'<span class="count">{escape(str(row["team"]))}</span></td>'
            f"<td>{_number(row['line_value'])}</td>"
            f"<td>{_number(row['predicted_value'])}</td>"
            f"<td><strong>{_number(row['actual_value'], 0)}</strong></td>"
            f"<td>{_number(row['abs_error'])}</td>"
            f"<td>{_number(row['line_abs_error'])}</td>" + others + "</tr>"
        )
    return f"<table><thead>{head}</thead><tbody>{''.join(body)}</tbody></table>"


def _games(night: pd.DataFrame, table) -> str:
    parts = []
    for _, game in night.groupby("game_id", sort=False):
        first = game.iloc[0]
        tip = _tip(first)
        title = escape(_matchup(first)) + (f' <span class="count">{tip}</span>' if tip else "")
        parts.append(f'<h3>{title}</h3><div class="scroll">{table(game)}</div>')
    return "".join(parts)


STYLE = """
:root {
  color-scheme: light dark;
  --ink: #1c2530; --soft: #5d6b7a; --rule: #d9dee4; --bg: #ffffff; --band: #f4f6f8;
}
@media (prefers-color-scheme: dark) {
  :root { --ink: #e6ebf0; --soft: #9aa7b4; --rule: #2c3540; --bg: #12171d; --band: #1a2129; }
}
body { font: 15px/1.5 system-ui, sans-serif; color: var(--ink); background: var(--bg); margin: 0; }
main { max-width: 1100px; margin: 0 auto; padding: 24px 16px 64px; }
h1 { font-size: 26px; margin: 0 0 4px; }
h2 { font-size: 20px; margin: 40px 0 4px; }
h3 { font-size: 16px; margin: 28px 0 8px; }
p { max-width: 72ch; }
.note, .count, .none { color: var(--soft); }
.count { font-size: 13px; font-weight: 400; }
.disclaimer {
  background: var(--band); border-left: 3px solid var(--soft);
  padding: 12px 16px; margin: 16px 0;
}
.scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
th, td {
  padding: 6px 10px; text-align: right;
  border-bottom: 1px solid var(--rule); white-space: nowrap;
}
th { font-size: 13px; font-weight: 600; color: var(--soft); }
th:first-child, td.name { text-align: left; }
.status {
  font-size: 12px; border: 1px solid var(--rule); border-radius: 4px;
  padding: 0 5px; margin-left: 4px;
}
"""

HOW_TO_READ = (
    "<p class='note'>Line is the middle of the sportsbooks' points lines at the snapshot. "
    "Gap is the prediction minus the line. Last 10 is the player's average across his last "
    "10 games. A number in brackets is the count of games behind the figure next to it: "
    "past games against this opponent, past games the model predicted for this player, "
    "and past games with a saved line for him. Lines have only been saved since late "
    "December 2026, so the line's past miss rests on very few games. REB to TOV are the "
    "model's averages for the other six stats, which have no line: 0.6 blocks means about "
    "six blocks in ten games like this one.</p>"
)


def render_fragment(table: pd.DataFrame, generated_at: datetime) -> str:
    """The part of the page that changes each run: the update time and the tables.

    The site keeps the title, the disclaimer and the styling, and places this
    inside its own page.
    """
    if table.empty:
        table = pd.DataFrame(columns=["is_final", "game_date"]).astype({"is_final": bool})
    upcoming = table[~table["is_final"]]
    final = table[table["is_final"]]
    updated = generated_at.astimezone(EASTERN).strftime("%B %-d, %Y, %-I:%M %p ET")
    parts = [f"<p class='note'>Updated {updated}.</p>"]
    if upcoming.empty:
        parts.append("<h2>Upcoming games</h2><p>No upcoming games have a prediction yet.</p>")
    for game_date, night in upcoming.groupby("game_date", sort=True):
        parts.append(f"<h2>Games on {pd.Timestamp(game_date).strftime('%A, %B %-d')}</h2>")
        snapshot = night["line_snapshot_ts"].max()
        if pd.isna(snapshot):
            parts.append("<p class='note'>No lines have been saved for these games yet.</p>")
        else:
            taken = pd.Timestamp(snapshot).tz_convert(EASTERN).strftime("%-I:%M %p ET")
            parts.append(f"<p class='note'>Lines as they stood at {taken}.</p>")
        parts.append(_games(night, _upcoming_table))
    for game_date, night in final.groupby("game_date", sort=True):
        parts.append(f"<h2>How {pd.Timestamp(game_date).strftime('%A, %B %-d')} went</h2>")
        summary = night_summary(night)
        if summary:
            parts.append(
                f"<p>On the {summary['players']} players with a points line, the model missed by "
                f"{summary['model_avg_miss']:.2f} points on average and the line by "
                f"{summary['line_avg_miss']:.2f}.</p>"
            )
        parts.append(
            "<p class='note'>The other six stats show the predicted average, "
            "then what happened.</p>"
        )
        parts.append(_games(night, _final_table))
    return "".join(parts)


def render(table: pd.DataFrame, generated_at: datetime) -> str:
    """A whole page that stands on its own, for looking at the tables locally."""
    return "".join(
        [
            "<!doctype html><html lang='en'><head><meta charset='utf-8'>",
            "<meta name='viewport' content='width=device-width, initial-scale=1'>",
            "<title>LineBreaker predictions</title>",
            f"<style>{STYLE}</style></head><body><main>",
            "<h1>LineBreaker predictions</h1>",
            f"<p class='disclaimer'>{escape(DISCLAIMER)}</p>",
            HOW_TO_READ,
            render_fragment(table, generated_at),
            "</main></body></html>",
        ]
    )


def build(con: duckdb.DuckDBPyConnection, generated_at: datetime) -> tuple[str, str]:
    """The stand-alone page and the fragment for the site, from one read of the warehouse."""
    table = players(load(con))
    return render(table, generated_at), render_fragment(table, generated_at)
