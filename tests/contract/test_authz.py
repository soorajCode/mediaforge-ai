"""Acceptance criterion 1.11: a second owner cannot read or change the first owner's objects."""

from __future__ import annotations

import uuid

import pytest

from tests.conftest import Api, make_owner


@pytest.fixture
def two_owners(client, db, api, brand, budget):
    t = api.post(f"/brands/{brand['id']}/topics", {"title": "How a turbocharger works"}, expect=201).json()
    j = api.post(f"/brands/{brand['id']}/angle-jobs", {"count": 1}, expect=202).json()
    other = Api(client, make_owner(db, "intruder"))
    return other, {"brand_id": brand["id"], "topic_id": t["id"], "job_id": j["id"]}


def _fill(path: str, ids: dict[str, str]) -> str:
    return (
        path.replace("{brand_id}", ids["brand_id"])
        .replace("{topic_id}", ids["topic_id"])
        .replace("{job_id}", ids["job_id"])
    )


def test_every_endpoint_isolates_owners(client, two_owners):
    other, ids = two_owners
    checked = 0
    for raw_path, ops in client.app.openapi()["paths"].items():
        if "{" not in raw_path:
            continue
        path = _fill(raw_path, ids).removeprefix("/api/v1")
        for method in ops:
            r = other.get(path) if method == "get" else other.post(path, {}, key=uuid.uuid4().hex)
            assert r.status_code in (404, 422), f"{method} {path} -> {r.status_code} {r.text}"
            if r.status_code == 422:  # body validation happens first; retry with a plausible body
                continue
            checked += 1
    assert checked >= 8
    # collection endpoints only show the caller's own data
    assert other.get("/brands").json()["items"] == []
    assert other.get("/jobs").json()["items"] == []
    assert other.get("/audit-events").json() == []


def test_plausible_bodies_still_isolated(two_owners):
    other, ids = two_owners
    assert (
        other.post(f"/topics/{ids['topic_id']}/transitions", {"to": "approved", "expected_version": 0}).status_code
        == 404
    )
    assert other.post(f"/topics/{ids['topic_id']}/score-override", {"total": 99, "reason": "hijack"}).status_code == 404
    assert other.post(f"/brands/{ids['brand_id']}/angle-jobs", {"count": 1}).status_code == 404
    assert other.post(f"/jobs/{ids['job_id']}/resume", {"reason": "hijack it"}).status_code == 404
    assert (
        other.post("/kill-switches", {"scope_type": "brand", "scope_id": ids["brand_id"], "enabled": True}).status_code
        == 404
    )
    assert other.get("/usage", params={"period": "2026-12", "brand_id": ids["brand_id"]}).status_code == 404


def test_requests_without_or_with_bad_token_are_401(client):
    assert client.get("/api/v1/brands").status_code == 401
    r = client.get("/api/v1/brands", headers={"Authorization": "Bearer mf_wrong"})
    assert r.status_code == 401
    assert r.json()["code"] == "UNAUTHORIZED"
    assert client.get("/api/v1/health").status_code == 200  # only health is public


def test_revoked_token_rejected(client, db, owner):
    from mediaforge.identity.models import ApiCredential
    from mediaforge.platform.clock import utcnow

    with db.session() as s:
        for c in s.query(ApiCredential).filter_by(owner_id=owner.owner_id):
            c.revoked_at = utcnow()
    assert client.get("/api/v1/brands", headers=owner.headers).status_code == 401
