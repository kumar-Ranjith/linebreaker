"""Stage 0 checks: the folder layout exists and git will never pick up data or secrets."""

import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

EXPECTED_DIRS = [
    "ingest",
    "transform/spark",
    "dbt",
    "models",
    "scheduler",
    "scripts",
    "tests",
    "docs",
]

# Paths that must be ignored by git. The files do not need to exist.
MUST_BE_IGNORED = [
    ".env",
    "data/bronze/odds/date=2026-12-19/events.json",
    "data/silver/player_games/data/part-0.parquet",
    "warehouse/linebreaker.duckdb",
    "mlruns/0/meta.yaml",
    "models/artifacts/points_ridge_v1.joblib",
]

# Paths that must stay trackable.
MUST_NOT_BE_IGNORED = [
    ".env.example",
    "docs/decisions.md",
    "docs/results/mae_by_market.png",
]


def is_ignored(path: str) -> bool:
    """Ask git whether it would ignore this path. Exit code 0 means ignored."""
    result = subprocess.run(
        ["git", "check-ignore", "--quiet", path],
        cwd=REPO_ROOT,
        check=False,
    )
    return result.returncode == 0


@pytest.mark.parametrize("folder", EXPECTED_DIRS)
def test_folder_exists(folder):
    assert (REPO_ROOT / folder).is_dir()


@pytest.mark.parametrize("path", MUST_BE_IGNORED)
def test_data_and_secrets_are_ignored(path):
    assert is_ignored(path), f"{path} would be committed"


@pytest.mark.parametrize("path", MUST_NOT_BE_IGNORED)
def test_docs_and_examples_are_tracked(path):
    assert not is_ignored(path), f"{path} is ignored but should be committed"


def test_env_example_has_no_key_value():
    for line in (REPO_ROOT / ".env.example").read_text().splitlines():
        if line.startswith("ODDS_API_KEY"):
            assert line.strip() == "ODDS_API_KEY=", "a real key is in .env.example"
