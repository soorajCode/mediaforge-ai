"""Acceptance criterion 1.8: same key + same body -> same resource; same key + different body -> 409."""

import pytest

from tests.conftest import BRAND


def test_replay_returns_same_resource(api):
    r1 = api.post("/brands", BRAND, key="k" * 20, expect=201)
    r2 = api.post("/brands", BRAND, key="k" * 20, expect=201)
    assert r1.json()["id"] == r2.json()["id"]
    assert r1.headers["Idempotent-Replayed"] == "false"
    assert r2.headers["Idempotent-Replayed"] == "true"
    assert len(api.get("/brands").json()["items"]) == 1


def test_key_reuse_with_different_body_is_409(api):
    api.post("/brands", BRAND, key="x" * 20, expect=201)
    r = api.post("/brands", BRAND | {"name": "Other"}, key="x" * 20)
    assert r.status_code == 409
    assert r.json()["code"] == "IDEMPOTENCY_MISMATCH"
    assert r.headers["content-type"].startswith("application/problem+json")


def test_missing_key_rejected(client, owner):
    r = client.post("/api/v1/brands", json=BRAND, headers=owner.headers)
    assert r.status_code == 422
    assert r.json()["code"] == "VALIDATION_FAILED"


def test_job_creation_is_not_duplicated(api, brand, budget):
    k = "job-key-123456789"
    a = api.post(f"/brands/{brand['id']}/angle-jobs", {"count": 2}, key=k, expect=202).json()
    b = api.post(f"/brands/{brand['id']}/angle-jobs", {"count": 2}, key=k, expect=202).json()
    assert a["id"] == b["id"]
    assert len(api.get("/jobs").json()["items"]) == 1


def test_failed_request_does_not_consume_key(api):
    k = "fail-key-123456789"
    r = api.post("/brands/NOPE/destination-accounts", {"platform": "youtube", "handle": "@x"}, key=k)
    assert r.status_code == 404
    brand = api.post("/brands", BRAND, expect=201).json()
    r = api.post(f"/brands/{brand['id']}/destination-accounts", {"platform": "youtube", "handle": "@x"}, key=k)
    # different path + body: key was never recorded because the first request rolled back
    assert r.status_code == 201


@pytest.mark.parametrize("path", ["/brands", "/budgets", "/kill-switches"])
def test_every_post_requires_key(client, owner, path):
    r = client.post("/api/v1" + path, json={}, headers=owner.headers)
    assert r.status_code == 422
