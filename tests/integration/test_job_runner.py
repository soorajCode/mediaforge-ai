"""Job runner behaviour: success, retries, budget waits, cancellation, resume, needs-review."""

from __future__ import annotations

import threading
from typing import Any

import pytest

from mediaforge.jobs import runner
from mediaforge.jobs.models import Job
from mediaforge.jobs.registry import JobDef, StepDef, register
from mediaforge.jobs.runner import Worker, enqueue, steps_of
from mediaforge.media.ports import LLMRequest, PermanentProviderError, RetryableProviderError
from mediaforge.workflow.models import AuditEvent

CALLS: dict[str, int] = {}


def _flaky(ctx: Any) -> dict[str, Any]:
    CALLS["flaky"] = CALLS.get("flaky", 0) + 1
    if CALLS["flaky"] < 3:
        raise RetryableProviderError("503 from fake provider")
    return {"ok": True}


def _always_retry(ctx: Any) -> dict[str, Any]:
    raise RetryableProviderError("still down")


def _permanent(ctx: Any) -> dict[str, Any]:
    raise PermanentProviderError("400 bad request")


def _boom(ctx: Any) -> dict[str, Any]:
    raise ZeroDivisionError("bug")


register(JobDef("t_flaky", (StepDef("a", _flaky, "idempotent_remote", 5),)))
register(JobDef("t_exhaust", (StepDef("a", _always_retry, "idempotent_remote", 2),)))
register(JobDef("t_perm", (StepDef("a", _permanent, "idempotent_remote"),)))
register(JobDef("t_boom", (StepDef("a", _boom, "pure"),)))


def _enqueue(db, owner_id: str, kind: str, payload: dict | None = None) -> str:
    with db.session() as s:
        return enqueue(s, owner_id, kind, payload or {}, actor="test").id


def _drain(worker: Worker, db, job_id: str) -> Job:
    import time

    for _ in range(200):
        worker.run_until_idle()
        with db.session() as s:
            j = s.get(Job, job_id)
            if j.status in ("SUCCEEDED", "FAILED", "CANCELED", "WAITING_BUDGET", "NEEDS_REVIEW"):
                return j
        time.sleep(0.02)
    raise AssertionError("job did not settle")


def test_retryable_errors_are_retried_with_backoff(db, owner, worker):
    CALLS.clear()
    jid = _enqueue(db, owner.owner_id, "t_flaky")
    j = _drain(worker, db, jid)
    assert j.status == "SUCCEEDED"
    with db.session() as s:
        assert steps_of(s, jid)[0].attempts == 3


def test_attempts_exhausted_fails(db, owner, worker):
    j = _drain(worker, db, _enqueue(db, owner.owner_id, "t_exhaust"))
    assert j.status == "FAILED"
    assert "attempts exhausted" in j.error["detail"]


def test_permanent_error_fails_immediately(db, owner, worker):
    j = _drain(worker, db, _enqueue(db, owner.owner_id, "t_perm"))
    assert j.status == "FAILED"
    with db.session() as s:
        assert steps_of(s, j.id)[0].attempts == 1


def test_unknown_exception_is_permanent(db, owner, worker):
    j = _drain(worker, db, _enqueue(db, owner.owner_id, "t_boom"))
    assert j.status == "FAILED"
    assert j.error["code"] == "INTERNAL_ERROR"


def test_angle_job_without_budget_waits_then_resumes(api, brand, db, worker):
    r = api.post(f"/brands/{brand['id']}/angle-jobs", {"count": 3}, expect=202)
    jid = r.json()["id"]
    j = _drain(worker, db, jid)
    assert j.status == "WAITING_BUDGET"
    assert j.error["code"] == "NO_BUDGET"
    assert api.get(f"/jobs/{jid}").json()["allowed_actions"] == ["cancel", "resume"]
    from mediaforge.platform.clock import budget_period, utcnow

    api.post(
        "/budgets",
        {
            "scope_type": "global",
            "period": budget_period(utcnow(), "Asia/Kolkata"),
            "cap": {"amount_minor": 100000, "currency": "INR"},
        },
        expect=200,
    )
    api.post(f"/jobs/{jid}/resume", {"reason": "budget configured"}, expect=202)
    j = _drain(worker, db, jid)
    assert j.status == "SUCCEEDED"
    assert len(j.result["topic_ids"]) == 3


def test_cancel_queued_and_running(api, brand, budget, db, worker, services):
    jid = api.post(f"/brands/{brand['id']}/angle-jobs", {"count": 2}, expect=202).json()["id"]
    assert api.post(f"/jobs/{jid}/cancel").json()["status"] == "CANCELED"
    assert api.post(f"/jobs/{jid}/cancel").status_code == 409  # terminal now

    # running: slow mock provider, cancel mid-flight
    services.llm.delay_s = 0.5  # type: ignore[attr-defined]
    jid2 = api.post(f"/brands/{brand['id']}/angle-jobs", {"count": 2}, expect=202).json()["id"]
    t = threading.Thread(target=worker.run_once)
    t.start()
    import time

    for _ in range(100):
        if api.get(f"/jobs/{jid2}").json()["status"] == "RUNNING":
            break
        time.sleep(0.01)
    assert api.post(f"/jobs/{jid2}/cancel").json()["status"] == "CANCEL_REQUESTED"
    t.join()
    worker.run_until_idle()
    body = api.get(f"/jobs/{jid2}").json()
    assert body["status"] == "CANCELED"
    usage = api.get("/usage", params={"period": budget["period"]}).json()
    assert usage["held"]["amount_minor"] == 0  # holds released


def test_non_idempotent_uncertain_call_goes_to_needs_review(db, owner, worker, services, brand, budget, api):
    """Simulate a crash after 'submitting' with a provider that has no idempotency support."""
    services.llm.supports_idempotency = False  # type: ignore[misc]
    jid = api.post(f"/brands/{brand['id']}/angle-jobs", {"count": 2}, expect=202).json()["id"]
    with db.session() as s:
        st = steps_of(s, jid)[0]
        st.checkpoint = {"phase": "submitting", "idem_key": "x"}
    j = _drain(worker, db, jid)
    assert j.status == "NEEDS_REVIEW"
    assert "will not retry automatically" in j.error["detail"]
    api.post(f"/jobs/{jid}/resume", {"reason": "checked provider console: not charged"}, expect=202)
    assert _drain(worker, db, jid).status == "SUCCEEDED"


def test_every_transition_is_audited(api, brand, budget, db, worker):
    jid = api.post(f"/brands/{brand['id']}/angle-jobs", {"count": 2}, expect=202).json()["id"]
    _drain(worker, db, jid)
    events = api.get("/audit-events", params={"entity_id": jid}).json()
    states = [e["to_state"] for e in reversed(events)]
    assert states == ["QUEUED", "RUNNING", "SUCCEEDED"]
    with db.session() as s:
        job = s.get(Job, jid)
        assert job.version == 2  # two transitions after creation
        assert s.query(AuditEvent).filter_by(entity_id=jid).count() == 3


def test_signal_job_in_mock_mode_records_unknown_not_zero(api, brand, db, worker):
    t = api.post(f"/brands/{brand['id']}/topics", {"title": "How a turbocharger works"}, expect=201).json()
    jid = api.post(f"/topics/{t['id']}/signal-jobs", {}, expect=202).json()["id"]
    assert _drain(worker, db, jid).status == "SUCCEEDED"
    detail = api.get(f"/topics/{t['id']}").json()
    kinds = {e["kind"]: e for e in detail["evidence"]}
    assert kinds["wikipedia_pageviews"]["value"] is None
    assert kinds["youtube_competition"]["value"] is None
    assert detail["score"]["components"]["demand"] is None


def test_lease_expiry_allows_reclaim(db, owner, services):
    _enqueue(db, owner.owner_id, "t_flaky")
    w1 = Worker(db, services, "w1")
    sid = w1.claim()  # claim but "crash" before executing
    assert sid
    w2 = Worker(db, services, "w2")
    assert w2.claim() is None  # lease still valid
    from datetime import timedelta

    from mediaforge.jobs.models import JobStep
    from mediaforge.platform.clock import utcnow

    with db.session() as s:
        s.get(JobStep, sid).lease_until = utcnow() - timedelta(seconds=1)
    assert w2.claim() == sid
    with db.session() as s:
        assert s.get(JobStep, sid).lease_owner == "w2"


@pytest.mark.parametrize("bad", ["QUEUED", "SUCCEEDED"])
def test_resume_only_from_blocked_states(api, brand, budget, db, worker, bad):
    jid = api.post(f"/brands/{brand['id']}/angle-jobs", {"count": 1}, expect=202).json()["id"]
    if bad == "SUCCEEDED":
        _drain(worker, db, jid)
    r = api.post(f"/jobs/{jid}/resume", {"reason": "try resume"})
    assert r.status_code == 409
    assert r.json()["code"] == "INVALID_TRANSITION"


def test_llm_request_type_is_frozen():
    req = LLMRequest(task="x", system="s", prompt="p")
    with pytest.raises(AttributeError):
        req.task = "y"  # type: ignore[misc]


def test_get_job_other_owner_not_found(db, owner):
    from mediaforge.platform.errors import NotFound

    jid = _enqueue(db, owner.owner_id, "t_flaky")
    with pytest.raises(NotFound), db.session() as s:
        runner.get_job(s, "someone-else", jid)
