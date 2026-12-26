"""Draw the architecture picture: where data comes from, where it is kept,
and what runs each step.

    python scripts/architecture_chart.py       # writes docs/architecture.png

The boxes and arrows are listed by hand below, so the picture changes only
when this file does. Keep it in step with the README.
"""

from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "docs" / "architecture.png"

COLORS = {
    "source": "#5b8c5a",
    "store": "#4f81bd",
    "step": "#d08c2e",
    "run": "#6b7280",
    "out": "#b5524c",
}
LABELS = {
    "source": "Outside source",
    "store": "Where data is kept",
    "step": "Code that moves or makes data",
    "run": "What starts and watches the runs",
    "out": "What is published",
}

# name: (kind, x, y, width, title, lines under the title)
BOXES = {
    "bdl": (
        "source",
        0.0,
        4.6,
        2.6,
        "balldontlie API",
        ["player game stats", "schedule, injuries"],
    ),
    "odds": (
        "source",
        0.0,
        2.6,
        2.6,
        "The Odds API",
        ["game lines, points props", "Kalshi and Polymarket"],
    ),
    "ingest": ("step", 3.4, 3.6, 2.2, "Pull scripts", ["Python, ingest/"]),
    "bronze": ("store", 6.4, 3.6, 2.4, "Bronze", ["raw JSON, unchanged", "private GitHub repo"]),
    "spark": ("step", 9.6, 3.6, 2.2, "PySpark jobs", ["clean, type, upsert", "then checks"]),
    "silver": ("store", 12.6, 3.6, 2.4, "Silver", ["Apache Iceberg tables", "Cloudflare R2"]),
    "dbt": ("step", 15.8, 3.6, 2.2, "dbt on DuckDB", ["star schema, features", "tests"]),
    "gold": ("store", 18.8, 3.6, 2.6, "Gold", ["one DuckDB file", "Cloudflare R2"]),
    "models": (
        "step",
        15.8,
        1.2,
        2.2,
        "Models",
        ["scikit-learn", "backtest and live"],
    ),
    "predictions": (
        "store",
        12.6,
        1.2,
        2.4,
        "Predictions",
        ["append-only files", "saved before tip-off"],
    ),
    "results": (
        "out",
        18.8,
        1.2,
        2.6,
        "Results report",
        ["averages and charts only", "docs/results/"],
    ),
    "worker": (
        "run",
        3.4,
        6.4,
        4.0,
        "Cloudflare Worker",
        ["starts each run on time"],
    ),
    "actions": (
        "run",
        8.6,
        6.4,
        7.0,
        "GitHub Actions",
        ["lines: every half hour, near tip-off", "nightly: pull, Silver, Gold, predict, score"],
    ),
    "alerts": (
        "run",
        16.8,
        6.4,
        4.6,
        "Alert and watchdog",
        ["open an issue when a run", "fails or never starts"],
    ),
}
HEIGHT = 1.3

# (from, to, label)
ARROWS = [
    ("bdl", "ingest", ""),
    ("odds", "ingest", ""),
    ("ingest", "bronze", ""),
    ("bronze", "spark", ""),
    ("spark", "silver", ""),
    ("silver", "dbt", ""),
    ("dbt", "gold", ""),
    ("gold", "models", "features"),
    ("models", "predictions", ""),
    ("predictions", "dbt", "scored next night"),
    ("gold", "results", ""),
    ("worker", "actions", ""),
    ("actions", "alerts", ""),
]


def edge_points(box_from, box_to):
    """Where an arrow leaves one box and meets the other: the middle of the
    facing sides."""
    _, x0, y0, w0, *_ = box_from
    _, x1, y1, w1, *_ = box_to
    c0 = (x0 + w0 / 2, y0 + HEIGHT / 2)
    c1 = (x1 + w1 / 2, y1 + HEIGHT / 2)
    same_row = abs(c0[1] - c1[1]) < 0.01
    if same_row:
        if c0[0] < c1[0]:
            return (x0 + w0, c0[1]), (x1, c1[1])
        return (x0, c0[1]), (x1 + w1, c1[1])
    overlap = x0 < x1 + w1 and x1 < x0 + w0
    if overlap:
        x = (max(x0, x1) + min(x0 + w0, x1 + w1)) / 2
        if c0[1] > c1[1]:
            return (x, y0), (x, y1 + HEIGHT)
        return (x, y0 + HEIGHT), (x, y1)
    if c0[0] < c1[0]:
        return (x0 + w0, c0[1]), (x1, c1[1])
    return (x0, c0[1]), (x1 + w1, c1[1])


def draw(out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Patch

    figure, axes = plt.subplots(figsize=(22, 8.2))

    # The band of things that run the pipeline, behind the top row.
    axes.add_patch(
        FancyBboxPatch(
            (3.0, 6.05),
            18.8,
            2.0,
            boxstyle="round,pad=0.05,rounding_size=0.15",
            facecolor="#f3f4f6",
            edgecolor="#d1d5db",
            linewidth=1,
        )
    )
    axes.text(
        3.25,
        7.82,
        "Everything runs in the cloud on a schedule; no personal computer is involved",
        fontsize=10.5,
        color="#374151",
        va="center",
    )
    axes.annotate(
        "",
        xy=(12.1, 4.95),
        xytext=(12.1, 6.05),
        arrowprops={"arrowstyle": "-|>", "color": "#6b7280", "linewidth": 1.4, "linestyle": "--"},
    )
    axes.text(12.3, 5.5, "runs every step", fontsize=10, color="#374151", va="center")

    for kind, x, y, width, title, lines in BOXES.values():
        axes.add_patch(
            FancyBboxPatch(
                (x, y),
                width,
                HEIGHT,
                boxstyle="round,pad=0.02,rounding_size=0.12",
                facecolor=COLORS[kind],
                edgecolor="white",
                linewidth=1.5,
            )
        )
        centre = x + width / 2
        axes.text(
            centre,
            y + HEIGHT - 0.32,
            title,
            ha="center",
            va="center",
            fontsize=12.5,
            fontweight="bold",
            color="white",
        )
        for index, line in enumerate(lines):
            axes.text(
                centre,
                y + HEIGHT - 0.68 - 0.3 * index,
                line,
                ha="center",
                va="center",
                fontsize=10,
                color="white",
            )

    for start, end, label in ARROWS:
        tail, head = edge_points(BOXES[start], BOXES[end])
        axes.add_patch(
            FancyArrowPatch(
                tail,
                head,
                arrowstyle="-|>",
                mutation_scale=16,
                linewidth=1.6,
                color="#374151",
                shrinkA=2,
                shrinkB=2,
            )
        )
        if label:
            middle_x, middle_y = (tail[0] + head[0]) / 2, (tail[1] + head[1]) / 2
            axes.text(
                middle_x + 0.12,
                middle_y,
                label,
                fontsize=10,
                color="#374151",
                va="center",
                ha="left",
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5},
            )

    axes.legend(
        handles=[Patch(color=COLORS[kind], label=LABELS[kind]) for kind in LABELS],
        loc="lower left",
        bbox_to_anchor=(0.0, 0.0),
        frameon=False,
        fontsize=10.5,
    )
    axes.set_xlim(-0.3, 21.9)
    axes.set_ylim(0.0, 8.3)
    axes.axis("off")
    figure.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(out, dpi=130, facecolor="white")
    plt.close(figure)


if __name__ == "__main__":
    draw(OUT)
    print(f"wrote {OUT.relative_to(REPO)}")
