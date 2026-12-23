"""Tests for scripts/lineage_chart.py: the graph read from dbt's manifest."""

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "lineage_chart", REPO / "scripts" / "lineage_chart.py"
)
lineage_chart = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lineage_chart)

MANIFEST = {
    "sources": {"source.p.silver.game": {"name": "game"}},
    "nodes": {
        "seed.p.dim_market": {"name": "dim_market", "resource_type": "seed"},
        "model.p.stg_game": {
            "name": "stg_game",
            "resource_type": "model",
            "fqn": ["p", "staging", "stg_game"],
            "depends_on": {"nodes": ["source.p.silver.game"]},
        },
        "model.p.dim_game": {
            "name": "dim_game",
            "resource_type": "model",
            "fqn": ["p", "marts", "dim_game"],
            "depends_on": {"nodes": ["model.p.stg_game", "seed.p.dim_market"]},
        },
        "test.p.not_null": {
            "name": "not_null",
            "resource_type": "test",
            "depends_on": {"nodes": ["model.p.dim_game"]},
        },
    },
}


def test_tests_are_left_out_and_a_source_keeps_its_own_name():
    kinds, parents = lineage_chart.read_graph(MANIFEST)
    assert kinds == {
        "silver.game": "source",
        "dim_market": "seed",
        "stg_game": "staging",
        "dim_game": "marts",
    }
    assert parents["stg_game"] == ["silver.game"]
    assert sorted(parents["dim_game"]) == ["dim_market", "stg_game"]
    assert parents["dim_market"] == []


def test_a_table_sits_one_column_right_of_its_furthest_parent():
    _, parents = lineage_chart.read_graph(MANIFEST)
    depth = lineage_chart.columns(parents)
    assert depth == {"silver.game": 0, "dim_market": 0, "stg_game": 1, "dim_game": 2}


def test_every_node_gets_a_height_between_0_and_1_and_none_share_a_spot():
    _, parents = lineage_chart.read_graph(MANIFEST)
    depth = lineage_chart.columns(parents)
    height = lineage_chart.rows(parents, depth)
    assert set(height) == set(parents)
    assert all(0 < h < 1 for h in height.values())
    spots = [(depth[name], height[name]) for name in parents]
    assert len(set(spots)) == len(spots)


def test_the_picture_is_written(tmp_path):
    kinds, parents = lineage_chart.read_graph(MANIFEST)
    out = tmp_path / "docs" / "lineage.png"
    lineage_chart.draw(kinds, parents, out)
    assert out.stat().st_size > 1000
