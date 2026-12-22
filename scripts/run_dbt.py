"""Run dbt with the settings it needs, without putting secrets in files.

    python scripts/run_dbt.py build                      # Silver in private storage
    SILVER_ROOT=/path/to/warehouse/silver python scripts/run_dbt.py build

With SILVER_ROOT set, dbt reads Silver from that local folder (target dev).
Without it, dbt reads Silver from the private bucket (target r2) using the R2
settings in the environment or in .env. The warehouse file is written to
WAREHOUSE_PATH, default warehouse/linebreaker.duckdb, which git ignores.
"""

import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
R2_NAMES = ("R2_ENDPOINT", "R2_BUCKET", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY")


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=value lines from a .env file. Missing file means no values."""
    values = {}
    if not path.exists():
        return values
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        values[name.strip()] = value.strip().strip("'\"")
    return values


def endpoint_host(endpoint: str) -> str:
    """DuckDB wants the endpoint without the scheme or a trailing slash."""
    return endpoint.removeprefix("https://").removeprefix("http://").rstrip("/")


def dbt_environment(
    environ: dict[str, str], env_file: dict[str, str]
) -> tuple[dict[str, str], str]:
    """The environment for dbt and the target to use."""
    env = dict(environ)
    default_path = str(REPO / "warehouse" / "linebreaker.duckdb")
    env["WAREHOUSE_PATH"] = env.get("WAREHOUSE_PATH") or default_path
    if env.get("SILVER_ROOT"):
        # Saved predictions sit next to the warehouse file unless told otherwise.
        local_root = str(Path(env["WAREHOUSE_PATH"]).parent)
        env["PREDICTIONS_ROOT"] = env.get("PREDICTIONS_ROOT") or local_root
        return env, "dev"

    settings = {name: environ.get(name) or env_file.get(name, "") for name in R2_NAMES}
    missing = [name for name, value in settings.items() if not value]
    if missing:
        raise SystemExit("missing settings: " + ", ".join(missing))
    env["SILVER_ROOT"] = f"s3://{settings['R2_BUCKET']}/warehouse/silver"
    env["PREDICTIONS_ROOT"] = f"s3://{settings['R2_BUCKET']}/warehouse"
    env["R2_ENDPOINT_HOST"] = endpoint_host(settings["R2_ENDPOINT"])
    # dbt keeps the values of DBT_ENV_SECRET_ variables out of its logs.
    env["DBT_ENV_SECRET_R2_ACCESS_KEY_ID"] = settings["R2_ACCESS_KEY_ID"]
    env["DBT_ENV_SECRET_R2_SECRET_ACCESS_KEY"] = settings["R2_SECRET_ACCESS_KEY"]
    return env, "r2"


def main(args: list[str]) -> int:
    env, target = dbt_environment(dict(os.environ), read_env_file(REPO / ".env"))
    Path(env["WAREHOUSE_PATH"]).parent.mkdir(parents=True, exist_ok=True)
    dbt = Path(sys.executable).parent / "dbt"
    command = [str(dbt), *args, "--target", target, "--profiles-dir", "."]
    return subprocess.run(command, cwd=REPO / "dbt", env=env).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["build"]))
