"""Topic API behaviour: scoring explanation, overrides, duplicates, transitions (1.2-1.5)."""

from __future__ import annotations


def test_create_topic_with_evidence_and_explanation(api, brand):
    t = api.post(
        f"/brands/{brand['id']}/topics",
        {
            "title": "How a car differential works",
            "evidence": [
                {"kind": "manual", "component": "audience_fit", "value": 80, "quality": "manual"},
                {"kind": "wikipedia_pageviews", "value": None, "quality": "actual", "note": "not fetched"},
            ],
        },
        expect=201,
    ).json()
    sc = t["score"]
    assert sc["components"]["audience_fit"] == 80
    assert sc["components"]["demand"] is None
    assert "unknown" in sc["explanation"]
    assert 0 < sc["coverage"] < 1
    assert t["allowed_transitions"] == ["approved", "archived", "duplicate", "rejected"]


def test_invalid_evidence_rejected(api, brand):
    r = api.post(
        f"/brands/{brand['id']}/topics",
        {
            "title": "How brakes work",
            "evidence": [{"kind": "llm_estimate", "component": "demand", "value": 50, "quality": "actual"}],
        },
    )
    assert r.status_code == 422  # LLM output must be labeled estimated
    r = api.post(
        f"/brands/{brand['id']}/topics",
        {
            "title": "How brakes work",
            "evidence": [{"kind": "manual", "component": "demand", "value": 150, "quality": "manual"}],
        },
    )
    assert r.status_code == 422


def test_override_requires_reason_and_reorders(api, brand):
    a = api.post(
        f"/brands/{brand['id']}/topics",
        {
            "title": "How a mechanical watch keeps time",
            "evidence": [{"kind": "manual", "component": "audience_fit", "value": 95, "quality": "manual"}],
        },
        expect=201,
    ).json()
    b = api.post(f"/brands/{brand['id']}/topics", {"title": "How concrete gets its strength"}, expect=201).json()
    order = [t["id"] for t in api.get(f"/brands/{brand['id']}/topics").json()["items"]]
    assert order.index(a["id"]) < order.index(b["id"])
    assert api.post(f"/topics/{b['id']}/score-override", {"total": 99, "reason": "no"}).status_code == 422
    sc = api.post(
        f"/topics/{b['id']}/score-override", {"total": 99, "reason": "Sponsor interest confirmed"}, expect=200
    ).json()
    assert sc["effective_total"] == 99
    assert sc["override_by"].startswith("owner:")
    order = [t["id"] for t in api.get(f"/brands/{brand['id']}/topics").json()["items"]]
    assert order[0] == b["id"]
    # override survives automatic rescoring
    api.post(
        f"/topics/{b['id']}/evidence",
        {"items": [{"kind": "manual", "component": "evergreen", "value": 90, "quality": "manual"}]},
        expect=200,
    )
    assert api.get(f"/topics/{b['id']}").json()["score"]["effective_total"] == 99
    # clearing
    sc = api.post(f"/topics/{b['id']}/score-override", {"total": None, "reason": "sponsor withdrew"}, expect=200).json()
    assert sc["effective_total"] == sc["total"]


def test_duplicates_are_flagged_hidden_and_restorable(api, brand):
    a = api.post(f"/brands/{brand['id']}/topics", {"title": "How a turbocharger works"}, expect=201).json()
    d = api.post(f"/brands/{brand['id']}/topics", {"title": "Turbochargers explained"}, expect=201).json()
    assert d["status"] == "duplicate"
    assert d["duplicate_of_id"] == a["id"]
    assert d["similar_topics"][0]["match"] == "exact"
    ids = [t["id"] for t in api.get(f"/brands/{brand['id']}/topics").json()["items"]]
    assert d["id"] not in ids
    ids = [
        t["id"] for t in api.get(f"/brands/{brand['id']}/topics", params={"include_duplicates": True}).json()["items"]
    ]
    assert d["id"] in ids
    t = api.post(
        f"/topics/{d['id']}/transitions",
        {"to": "candidate", "expected_version": d["version"], "reason": "Different angle: turbo lag only"},
        expect=200,
    ).json()
    assert t["status"] == "candidate"
    assert t["duplicate_of_id"] is None


def test_transition_guards_and_optimistic_concurrency(api, brand):
    t = api.post(f"/brands/{brand['id']}/topics", {"title": "How GPS knows where you are"}, expect=201).json()
    r = api.post(f"/topics/{t['id']}/transitions", {"to": "approved", "expected_version": 5})
    assert r.status_code == 409
    assert r.json()["code"] == "VERSION_CONFLICT"
    t2 = api.post(
        f"/topics/{t['id']}/transitions", {"to": "approved", "expected_version": t["version"]}, expect=200
    ).json()
    r = api.post(f"/topics/{t['id']}/transitions", {"to": "duplicate", "expected_version": t2["version"]})
    assert r.status_code == 409
    assert r.json()["code"] == "INVALID_TRANSITION"
    assert "candidate" in r.json()["extra"]["allowed"]
    events = api.get("/audit-events", params={"entity_id": t["id"]}).json()
    assert [e["to_state"] for e in reversed(events)] == ["candidate", "approved"]


def test_destination_accounts_and_profiles(api, brand):
    api.post(f"/brands/{brand['id']}/destination-accounts", {"platform": "youtube", "handle": "@eu"}, expect=201)
    r = api.post(f"/brands/{brand['id']}/destination-accounts", {"platform": "youtube", "handle": "@eu"})
    assert r.status_code == 422
    r = api.post(f"/brands/{brand['id']}/destination-accounts", {"platform": "tiktok", "handle": "@eu"})
    assert r.status_code == 422  # not an enabled platform
    r = api.post(
        f"/brands/{brand['id']}/destination-accounts",
        {"platform": "instagram", "handle": "eu", "connection_mode": "api"},
    )
    assert r.status_code == 422  # API connections arrive with connectors (ADR-0011)
    profiles = api.get("/capability-profiles").json()
    assert {p["platform"] for p in profiles} == {"youtube", "instagram", "facebook"}
    yt = next(p for p in profiles if p["platform"] == "youtube")
    assert yt["spec"]["title_max_chars"] is None  # unverified facts stay unknown


def test_budget_and_kill_switch_endpoints(api, brand, budget):
    assert budget["cap"]["amount_minor"] == 500_000
    r = api.post(
        "/budgets",
        {"scope_type": "global", "period": budget["period"], "cap": {"amount_minor": 100, "currency": "USD"}},
    )
    assert r.status_code == 422
    ks = api.post("/kill-switches", {"scope_type": "global", "enabled": True, "reason": "holiday"}, expect=200).json()
    assert ks["enabled"] is True
    u = api.get("/usage", params={"period": budget["period"]}).json()
    assert u["kill_switch"] is True
    j = api.post(f"/brands/{brand['id']}/angle-jobs", {"count": 1}, expect=202).json()
    from mediaforge.jobs.runner import Worker  # noqa: F401

    assert j["status"] == "QUEUED"


def test_problem_details_shape(api):
    r = api.get("/brands/does-not-exist")
    body = r.json()
    assert r.status_code == 404
    assert set(body) >= {"type", "title", "status", "code", "detail", "instance"}
