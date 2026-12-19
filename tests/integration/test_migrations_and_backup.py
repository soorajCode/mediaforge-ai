from __future__ import annotations

import sqlite3
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext

from mediaforge.platform.backup import backup_sqlite
from mediaforge.platform.db import Base, make_engine

ROOT = Path(__file__).resolve().parents[2]


def _cfg(url: str) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.attributes["url"] = url
    return cfg


def test_migrations_match_models(tmp_path, settings, db_url_kind):
    url = settings.database_url or f"sqlite:///{tmp_path / 'm.db'}"
    if db_url_kind == "postgres":
        Base.metadata.drop_all(make_engine(url))
        with make_engine(url).begin() as c:
            c.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    command.upgrade(_cfg(url), "head")
    engine = make_engine(url)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    assert diff == []
    command.downgrade(_cfg(url), "base")
    engine.dispose()


def test_backup_is_consistent(tmp_path, db, owner, settings):
    if not db.is_sqlite:
        return
    src = Path(settings.resolved_database_url.removeprefix("sqlite:///"))
    (settings.assets_dir).mkdir(parents=True, exist_ok=True)
    (settings.assets_dir / "x.bin").write_bytes(b"abc")
    target = backup_sqlite(src, settings.assets_dir, tmp_path / "bk")
    con = sqlite3.connect(target)
    assert con.execute("select count(*) from owner").fetchone()[0] == 1
    con.close()
    manifest = next((tmp_path / "bk").glob("*.assets.json")).read_text()
    assert "ba7816bf" in manifest  # sha256("abc")
