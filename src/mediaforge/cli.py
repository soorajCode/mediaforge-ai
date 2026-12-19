"""Command line entry point: ``mediaforge --help``."""

from __future__ import annotations

import signal
import threading
from pathlib import Path

import typer
from alembic import command
from alembic.config import Config
from sqlalchemy import select

from mediaforge.models import open_database
from mediaforge.platform.config import get_settings
from mediaforge.platform.db import Database
from mediaforge.platform.logging import configure_logging

app = typer.Typer(help="MediaForge AI", no_args_is_help=True)
ROOT = Path(__file__).resolve().parents[2]


def _db() -> Database:
    s = get_settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return open_database(s.resolved_database_url)


@app.command()
def migrate() -> None:
    """Apply database migrations (alembic upgrade head)."""
    s = get_settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.attributes["url"] = s.resolved_database_url
    command.upgrade(cfg, "head")
    typer.echo("migrations applied")


@app.command()
def init(owner_name: str = typer.Option("Owner", help="Display name of the owner")) -> None:
    """Migrate, load capability profiles and create the owner with an API token (stored in the keychain)."""
    from mediaforge.catalog.service import load_capability_profiles
    from mediaforge.identity.models import Owner
    from mediaforge.identity.service import create_owner, issue_token
    from mediaforge.platform.secrets import set_secret

    migrate()
    db = _db()
    with db.session() as s:
        load_capability_profiles(s)
        owner = s.scalar(select(Owner).limit(1))
        if owner is not None:
            typer.echo(f"Owner already exists ({owner.id}). Use 'mediaforge token' to issue a new token.")
            return
        owner = create_owner(s, owner_name)
        token = issue_token(s, owner.id, "studio")
    stored = set_secret("owner_token", token)
    typer.echo(f"Owner created: {owner.id}")
    if stored:
        typer.echo("Owner token stored in the system keychain (service 'mediaforge', account 'owner_token').")
    typer.echo("Owner token (shown once; paste into Studio):")
    typer.echo(token)


@app.command()
def token(label: str = "studio") -> None:
    """Issue an additional owner token."""
    from mediaforge.identity.models import Owner
    from mediaforge.identity.service import issue_token

    db = _db()
    with db.session() as s:
        owner = s.scalar(select(Owner).limit(1))
        if owner is None:
            typer.echo("Run 'mediaforge init' first", err=True)
            raise typer.Exit(1)
        typer.echo(issue_token(s, owner.id, label))


@app.command()
def serve(reload: bool = False) -> None:
    """Run the API on the loopback interface."""
    import uvicorn

    s = get_settings()
    configure_logging()
    uvicorn.run("mediaforge.api.main:app", host=s.host, port=s.port, reload=reload)


@app.command()
def worker() -> None:
    """Run the job worker until interrupted."""
    from mediaforge.jobs.runner import Worker
    from mediaforge.jobs.services import build_services

    configure_logging()
    s = get_settings()
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    Worker(_db(), build_services(s)).run_forever(stop)


@app.command("demo-inc1")
def demo_inc1() -> None:
    """Seed the Increment 1 demo (brand, 3 destinations, 25 topics, budgets) and print the scored backlog."""
    from mediaforge.demo.seed import seed
    from mediaforge.discovery.service import DedupeConfig, list_topics
    from mediaforge.finance import service as fin
    from mediaforge.identity.models import Owner
    from mediaforge.jobs.services import build_services
    from mediaforge.platform.clock import budget_period, utcnow
    from mediaforge.platform.money import Money

    s = get_settings()
    db = _db()
    svc = build_services(s)
    cfg = DedupeConfig(svc.embedder, svc.semantic_threshold, s.near_exact_threshold)
    with db.session() as ses:
        owner = ses.scalar(select(Owner).limit(1))
        if owner is None:
            typer.echo("Run 'mediaforge init' first", err=True)
            raise typer.Exit(1)
        brand = seed(ses, owner.id, cfg, actor="cli:demo")
        period = budget_period(utcnow(), s.timezone)
        fin.set_budget(ses, owner.id, "global", None, period, Money.of(5000, "INR"))
        fin.set_budget(ses, owner.id, "brand", brand.id, period, Money.of(4000, "INR"))
        rows = list_topics(ses, owner.id, brand.id, include_duplicates=False)
        typer.echo(f"Brand {brand.name} ({brand.id}); budgets for {period}: global INR 5,000, brand INR 4,000")
        typer.echo(f"{'#':>2}  {'score':>5}  {'cover':>5}  title")
        for i, (t, c) in enumerate(rows, 1):
            score = f"{c.total:>5.1f}  {c.coverage:>5.0%}" if c else "    -      -"
            typer.echo(f"{i:>2}  {score}  {t.title}")


@app.command()
def backup(dest: Path = typer.Option(None, envvar="MEDIAFORGE_BACKUP_DIR")) -> None:
    """Online backup of the SQLite database plus an asset manifest."""
    from mediaforge.platform.backup import backup_sqlite

    s = get_settings()
    url = s.resolved_database_url
    if not url.startswith("sqlite:///"):
        typer.echo("backup command supports SQLite; use pg_dump for PostgreSQL", err=True)
        raise typer.Exit(1)
    target = backup_sqlite(Path(url.removeprefix("sqlite:///")), s.assets_dir, dest or s.data_dir / "backups")
    typer.echo(f"backup written: {target}")


@app.command("export-openapi")
def export_openapi(out: Path = typer.Option(ROOT / "docs/api/openapi-v1-implemented.json")) -> None:
    """Write the OpenAPI document generated from the running code (the implemented contract)."""
    import json

    from mediaforge.api.app import create_app

    spec = create_app().openapi()
    out.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    typer.echo(f"wrote {out} ({len(spec['paths'])} paths)")


if __name__ == "__main__":
    app()
