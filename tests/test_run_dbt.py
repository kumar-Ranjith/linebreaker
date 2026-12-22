"""Tests for scripts/run_dbt.py and a parse of the dbt project."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("run_dbt", REPO / "scripts" / "run_dbt.py")
run_dbt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_dbt)

R2 = {
    "R2_ENDPOINT": "https://account.example.com/",
    "R2_BUCKET": "bucket",
    "R2_ACCESS_KEY_ID": "id-value",
    "R2_SECRET_ACCESS_KEY": "secret-value",
}


def test_env_file_lines_are_read_and_comments_skipped(tmp_path):
    path = tmp_path / ".env"
    path.write_text("# note\nA=1\n\nB = 'two'\nC=\"x=y\"\nnot a setting\n")
    assert run_dbt.read_env_file(path) == {"A": "1", "B": "two", "C": "x=y"}


def test_a_missing_env_file_gives_no_values(tmp_path):
    assert run_dbt.read_env_file(tmp_path / "none") == {}


def test_endpoint_host_drops_the_scheme_and_trailing_slash():
    assert run_dbt.endpoint_host("https://account.example.com/") == "account.example.com"
    assert run_dbt.endpoint_host("account.example.com") == "account.example.com"


def test_a_local_silver_folder_selects_the_dev_target():
    env, target = run_dbt.dbt_environment({"SILVER_ROOT": "/lake/silver"}, R2)
    assert target == "dev"
    assert env["SILVER_ROOT"] == "/lake/silver"
    assert "DBT_ENV_SECRET_R2_SECRET_ACCESS_KEY" not in env


def test_without_a_local_folder_the_bucket_is_used():
    env, target = run_dbt.dbt_environment({}, R2)
    assert target == "r2"
    assert env["SILVER_ROOT"] == "s3://bucket/warehouse/silver"
    assert env["R2_ENDPOINT_HOST"] == "account.example.com"
    assert env["DBT_ENV_SECRET_R2_ACCESS_KEY_ID"] == "id-value"
    assert env["DBT_ENV_SECRET_R2_SECRET_ACCESS_KEY"] == "secret-value"


def test_predictions_are_looked_for_next_to_the_local_warehouse_or_in_the_bucket():
    env, _ = run_dbt.dbt_environment({"SILVER_ROOT": "/s", "WAREHOUSE_PATH": "/data/w.duckdb"}, {})
    assert env["PREDICTIONS_ROOT"] == "/data"
    env, _ = run_dbt.dbt_environment({}, R2)
    assert env["PREDICTIONS_ROOT"] == "s3://bucket/warehouse"


def test_the_environment_wins_over_the_env_file():
    env, _ = run_dbt.dbt_environment({"R2_BUCKET": "from-environment"}, R2)
    assert env["SILVER_ROOT"] == "s3://from-environment/warehouse/silver"


def test_missing_settings_are_named_without_showing_any_value():
    partial = {**R2, "R2_SECRET_ACCESS_KEY": ""}
    with pytest.raises(SystemExit) as error:
        run_dbt.dbt_environment({}, partial)
    message = str(error.value)
    assert "R2_SECRET_ACCESS_KEY" in message
    assert "id-value" not in message


def test_the_warehouse_path_defaults_to_the_ignored_folder():
    env, _ = run_dbt.dbt_environment({"SILVER_ROOT": "/lake/silver"}, {})
    assert env["WAREHOUSE_PATH"].endswith("warehouse/linebreaker.duckdb")
    env, _ = run_dbt.dbt_environment({"SILVER_ROOT": "/s", "WAREHOUSE_PATH": "/tmp/w.duckdb"}, {})
    assert env["WAREHOUSE_PATH"] == "/tmp/w.duckdb"


def test_the_dbt_project_parses(tmp_path):
    """Every model, source and test in the project is valid dbt."""
    dbt = Path(sys.executable).parent / "dbt"
    if not dbt.exists():
        pytest.skip("dbt is not installed")
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(tmp_path),
        "SILVER_ROOT": str(tmp_path / "silver"),
        "WAREHOUSE_PATH": str(tmp_path / "w.duckdb"),
        "PREDICTIONS_ROOT": str(tmp_path),
    }
    command = [str(dbt), "parse", "--target", "dev", "--profiles-dir", ".", "--no-partial-parse"]
    command += ["--target-path", str(tmp_path / "target"), "--log-path", str(tmp_path / "logs")]
    result = subprocess.run(command, cwd=REPO / "dbt", env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-2000:]
