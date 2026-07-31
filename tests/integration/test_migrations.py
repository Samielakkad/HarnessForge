from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command


def test_initial_migration_upgrades_empty_database_and_downgrades(tmp_path: Path) -> None:
    project_root = Path(__file__).parents[2]
    database_path = tmp_path / "migration.db"
    config = Config(str(project_root / "alembic.ini"))
    config.set_main_option("script_location", str(project_root / "apps" / "api" / "alembic"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")

    command.upgrade(config, "head")

    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    tables = set(inspect(engine).get_table_names())
    assert {
        "alembic_version",
        "tasks",
        "repository_snapshots",
        "harness_configs",
        "runs",
        "run_events",
        "artifacts",
        "evaluations",
        "experiments",
        "github_exports",
    } <= tables

    command.downgrade(config, "base")

    remaining = set(inspect(engine).get_table_names())
    assert remaining == {"alembic_version"}
