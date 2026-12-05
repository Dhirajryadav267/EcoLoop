"""Migrations must build exactly the schema the models describe."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

import app.models  # noqa: F401
from app.db.base import Base

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _config(url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.cmd_opts = type("Opts", (), {"x": [f"db_url={url}"]})()
    return cfg


def test_upgrade_matches_models_and_downgrade_is_clean(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'migrations.db'}"
    cfg = _config(url)

    command.upgrade(cfg, "head")
    engine = create_engine(url)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], f"Models and migrations differ: {diff}"

    command.downgrade(cfg, "base")
    remaining = set(inspect(engine).get_table_names()) - {"alembic_version"}
    assert remaining == set()
    engine.dispose()


def test_0004_reopens_onboarding_only_for_incomplete_non_admin_accounts(tmp_path: Path) -> None:
    import uuid

    from sqlalchemy import text

    url = f"sqlite:///{tmp_path / 'data.db'}"
    cfg = _config(url)
    command.upgrade(cfg, "0003")
    engine = create_engine(url)
    ids = {name: uuid.uuid4().hex for name in ("bare", "complete", "admin")}
    with engine.begin() as conn:
        for name, uid in ids.items():
            conn.execute(text(
                "INSERT INTO users (id, email, email_verified, is_active, onboarding_completed, must_change_password, created_at, updated_at) "
                "VALUES (:id, :email, 1, 1, 1, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"), {"id": uid, "email": f"{name}@example.org"})
        conn.execute(text(
            "INSERT INTO profiles (id, user_id, full_name, phone, latitude, longitude, created_at, updated_at) "
            "VALUES (:pid, :uid, 'C', '+911234567', 18.5, 73.8, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"),
            {"pid": uuid.uuid4().hex, "uid": ids["complete"]})
        conn.execute(text("INSERT INTO user_roles (id, user_id, role, created_at) VALUES (:id, :uid, 'admin', CURRENT_TIMESTAMP)"),
                     {"id": uuid.uuid4().hex, "uid": ids["admin"]})

    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        flags = dict(conn.execute(text("SELECT email, onboarding_completed FROM users")).all())
    assert flags == {"bare@example.org": 0, "complete@example.org": 1, "admin@example.org": 1}
    engine.dispose()
