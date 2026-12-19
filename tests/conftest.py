from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from mediaforge.api.app import create_app
from mediaforge.catalog.service import load_capability_profiles
from mediaforge.identity.service import create_owner, issue_token
from mediaforge.jobs.context import Services
from mediaforge.jobs.runner import Worker
from mediaforge.jobs.services import build_services
from mediaforge.models import open_database
from mediaforge.platform.config import Settings
from mediaforge.platform.db import Base, Database

PG_URL = os.environ.get("MEDIAFORGE_TEST_POSTGRES_URL")


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    if "db_url_kind" in metafunc.fixturenames:
        kinds = ["sqlite"] + (["postgres"] if PG_URL else [])
        metafunc.parametrize("db_url_kind", kinds)


@pytest.fixture
def db_url_kind() -> str:  # overridden by parametrization where requested
    return "sqlite"


@pytest.fixture
def settings(tmp_path: Path, db_url_kind: str) -> Settings:
    url = None
    if db_url_kind == "postgres":
        url = PG_URL
    return Settings(
        data_dir=tmp_path,
        database_url=url,
        mock_ledger_path=tmp_path / "mock_ledger.jsonl",
        worker_lease_s=2.0,
        worker_poll_interval_s=0.05,
        retry_base_s=0.01,
        retry_max_s=0.05,
    )


@pytest.fixture
def db(settings: Settings) -> Iterator[Database]:
    database = open_database(settings.resolved_database_url)
    if not database.is_sqlite:
        Base.metadata.drop_all(database.engine)
    database.create_all()
    with database.session() as s:
        load_capability_profiles(s)
    yield database
    if not database.is_sqlite:
        with database.engine.begin() as c:
            c.execute(text("SELECT 1"))
        Base.metadata.drop_all(database.engine)
    database.dispose()


@pytest.fixture
def services(settings: Settings) -> Services:
    return build_services(settings)


@dataclass
class OwnerCtx:
    owner_id: str
    token: str

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


def make_owner(db: Database, name: str = "owner") -> OwnerCtx:
    with db.session() as s:
        o = create_owner(s, name)
        tok = issue_token(s, o.id)
    return OwnerCtx(o.id, tok)


@pytest.fixture
def owner(db: Database) -> OwnerCtx:
    return make_owner(db)


@pytest.fixture
def client(settings: Settings, db: Database, services: Services) -> Iterator[TestClient]:
    app = create_app(settings, db, services)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def worker(db: Database, services: Services) -> Worker:
    return Worker(db, services, worker_id="test-worker")


class Api:
    """Thin helper around TestClient that adds auth and idempotency keys."""

    def __init__(self, client: TestClient, owner: OwnerCtx) -> None:
        self.c = client
        self.owner = owner

    def get(self, path: str, **kw: Any) -> Any:
        return self.c.get("/api/v1" + path, headers=self.owner.headers, **kw)

    def post(self, path: str, body: Any = None, key: str | None = None, expect: int | None = None) -> Any:
        h = self.owner.headers | {"Idempotency-Key": key or uuid.uuid4().hex}
        r = self.c.post("/api/v1" + path, json=body if body is not None else {}, headers=h)
        if expect is not None:
            assert r.status_code == expect, r.text
        return r


@pytest.fixture
def api(client: TestClient, owner: OwnerCtx) -> Api:
    return Api(client, owner)


BRAND = {
    "name": "Engineering Unseen",
    "niche": "engineering explainers",
    "audience": "global English",
    "languages": ["en"],
    "pillars": ["cars", "aircraft"],
}


@pytest.fixture
def brand(api: Api) -> dict[str, Any]:
    r = api.post("/brands", BRAND, expect=201)
    return dict(r.json())


@pytest.fixture
def budget(api: Api) -> dict[str, Any]:
    from mediaforge.platform.clock import budget_period, utcnow

    period = budget_period(utcnow(), "Asia/Kolkata")
    r = api.post(
        "/budgets",
        {"scope_type": "global", "period": period, "cap": {"amount_minor": 500_000, "currency": "INR"}},
        expect=200,
    )
    return dict(r.json())
