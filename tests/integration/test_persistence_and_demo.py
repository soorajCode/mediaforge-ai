"""Acceptance criterion 1.1: brand, 3 destination accounts and 25 distinct topics persist across restart."""

from __future__ import annotations

from fastapi.testclient import TestClient

from mediaforge.api.app import create_app
from mediaforge.demo.seed import seed, seed_topics
from mediaforge.discovery.service import DedupeConfig
from mediaforge.models import open_database


def test_seed_persists_across_restart(settings, db, owner, services):
    cfg = DedupeConfig(services.embedder, services.semantic_threshold)
    with db.session() as s:
        brand = seed(s, owner.owner_id, cfg, actor="test")
        brand_id = brand.id
    assert len(seed_topics()) == 25
    db.dispose()

    # "restart": brand-new engine, app and client on the same database file
    db2 = open_database(settings.resolved_database_url)
    app = create_app(settings, db2, services)
    with TestClient(app) as c:
        h = owner.headers
        accounts = c.get(f"/api/v1/brands/{brand_id}/destination-accounts", headers=h).json()
        assert sorted(a["platform"] for a in accounts) == ["facebook", "instagram", "youtube"]
        assert all(a["capability_profile"] is not None for a in accounts)
        topics = c.get(f"/api/v1/brands/{brand_id}/topics", headers=h).json()["items"]
        assert len(topics) == 25  # none were flagged as duplicates of each other
        assert len({t["title"] for t in topics}) == 25
        scores = [t["score"]["effective_total"] for t in topics]
        assert scores == sorted(scores, reverse=True)
        detail = c.get(f"/api/v1/topics/{topics[0]['id']}", headers=h).json()
        unknown = [e for e in detail["evidence"] if e["value"] is None]
        assert unknown
        assert all(e["note"] for e in unknown)
        assert detail["score"]["components"]["demand"] is None
    # seeding twice is a no-op
    with db2.session() as s:
        assert seed(s, owner.owner_id, cfg, actor="test").id == brand_id
    db2.dispose()
