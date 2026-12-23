"""Draw the dbt lineage graph as a picture, from dbt's own manifest.

    python scripts/run_dbt.py docs generate
    python scripts/lineage_chart.py            # writes docs/lineage.png

dbt writes `dbt/target/manifest.json`, which lists every source, seed and
model and what each one reads. This script lays those out left to right: a
table sits one column to the right of the furthest thing it depends on.
Tests are left out so the picture stays readable.
"""

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MANIFEST = REPO / "dbt" / "target" / "manifest.json"
OUT = REPO / "docs" / "lineage.png"

COLORS = {
    "source": "#5b8c5a",
    "seed": "#8a6fb0",
    "staging": "#4f81bd",
    "features": "#d08c2e",
    "marts": "#b5524c",
}
LABELS = {
    "source": "Silver (Iceberg)",
    "seed": "Seed file",
    "staging": "Staging view",
    "features": "Feature table",
    "marts": "Star schema and scores",
}


def read_graph(manifest: dict) -> tuple[dict[str, str], dict[str, list[str]]]:
    """Node name -> kind, and node name -> the names it reads from."""
    kept = {}
    for node_id, node in manifest["sources"].items():
        kept[node_id] = (node["name"], "source")
    for node_id, node in manifest["nodes"].items():
        if node["resource_type"] == "seed":
            kept[node_id] = (node["name"], "seed")
        elif node["resource_type"] == "model":
            # The folder a model sits in is its layer: staging, features, marts.
            kept[node_id] = (node["name"], node["fqn"][1])

    kinds = {}
    parents = {}
    for name, kind in kept.values():
        # A source and a model can share a name (game, team), so sources get
        # a prefix to keep them apart.
        label = f"silver.{name}" if kind == "source" else name
        kinds[label] = kind
        parents[label] = []
    for node_id, (name, kind) in kept.items():
        if kind == "source":
            continue
        # A seed reads nothing, and dbt gives it no list of parents.
        for parent_id in manifest["nodes"][node_id].get("depends_on", {}).get("nodes", []):
            if parent_id in kept:
                parent_name, parent_kind = kept[parent_id]
                parent = f"silver.{parent_name}" if parent_kind == "source" else parent_name
                parents[name].append(parent)
    return kinds, parents


def columns(parents: dict[str, list[str]]) -> dict[str, int]:
    """Column of each node: one more than its furthest parent."""
    depth: dict[str, int] = {}

    def depth_of(name: str) -> int:
        if name not in depth:
            depth[name] = 1 + max((depth_of(p) for p in parents[name]), default=-1)
        return depth[name]

    for name in parents:
        depth_of(name)
    return depth


def rows(parents: dict[str, list[str]], depth: dict[str, int]) -> dict[str, float]:
    """Height of each node, from 0 (top) to 1. Within a column, nodes are
    put in the order of the average height of the nodes they connect to.
    Going over the columns a few times, left to right and back, untangles
    most of the lines."""
    children: dict[str, list[str]] = {name: [] for name in parents}
    for name, its_parents in parents.items():
        for parent in its_parents:
            children[parent].append(name)

    by_column: dict[int, list[str]] = {}
    for name in sorted(depth):
        by_column.setdefault(depth[name], []).append(name)
    height: dict[str, float] = {}

    def place(column: int, neighbours: dict[str, list[str]]) -> None:
        names = by_column[column]

        def pull(name: str) -> float:
            known = [height[n] for n in neighbours[name] if n in height]
            return sum(known) / len(known) if known else height.get(name, 0.5)

        names.sort(key=pull)
        for position, name in enumerate(names):
            height[name] = (position + 0.5) / len(names)

    order = sorted(by_column)
    for _ in range(6):
        for column in order:
            place(column, parents)
        for column in reversed(order):
            place(column, children)
    return height


def draw(kinds: dict[str, str], parents: dict[str, list[str]], out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch, PathPatch
    from matplotlib.path import Path as CurvePath

    depth = columns(parents)
    height = rows(parents, depth)
    last_column = max(depth.values())

    figure, axes = plt.subplots(figsize=(22, 12))
    for name, its_parents in parents.items():
        x1, y1 = depth[name], 1 - height[name]
        for parent in its_parents:
            x0, y0 = depth[parent], 1 - height[parent]
            middle = (x0 + x1) / 2
            curve = CurvePath(
                [(x0, y0), (middle, y0), (middle, y1), (x1, y1)],
                [CurvePath.MOVETO, CurvePath.CURVE4, CurvePath.CURVE4, CurvePath.CURVE4],
            )
            line = PathPatch(curve, fill=False, edgecolor="#9aa3ad", linewidth=0.8, alpha=0.7)
            axes.add_patch(line)
    for name, kind in kinds.items():
        axes.text(
            depth[name],
            1 - height[name],
            name,
            ha="center",
            va="center",
            fontsize=9,
            color="white",
            bbox={"boxstyle": "round,pad=0.35", "facecolor": COLORS[kind], "edgecolor": "none"},
            zorder=3,
        )

    axes.set_xlim(-0.5, last_column + 0.5)
    axes.set_ylim(-0.02, 1.02)
    axes.axis("off")
    axes.legend(
        handles=[Patch(facecolor=COLORS[k], label=LABELS[k]) for k in COLORS],
        loc="lower center",
        ncol=len(COLORS),
        frameon=False,
        fontsize=11,
    )
    axes.set_title(
        f"LineBreaker dbt lineage: {len(kinds)} sources, seeds and models (tests not shown)",
        fontsize=14,
    )
    figure.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(out, dpi=110)
    plt.close(figure)


def main() -> int:
    if not MANIFEST.exists():
        print("no manifest: run `python scripts/run_dbt.py docs generate` first")
        return 1
    kinds, parents = read_graph(json.loads(MANIFEST.read_text()))
    draw(kinds, parents, OUT)
    print(f"wrote {OUT.relative_to(REPO)} with {len(kinds)} nodes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
