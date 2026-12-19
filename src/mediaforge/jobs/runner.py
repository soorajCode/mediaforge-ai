"""Database-backed durable job runner (ADR-0003).

Guarantees:
* A step is executed by at most one worker at a time (lease + ``BEGIN IMMEDIATE`` / ``FOR UPDATE SKIP LOCKED``).
* A crashed worker's step is re-claimed after its lease expires and resumes from its checkpoint.
* Paid calls are never repeated blindly: see :meth:`StepContext.paid_llm_call`.
* Every job/step status change goes through the workflow service and is audited.
"""

from __future__ import annotations

import logging
import os
import random
import socket
import threading
import time
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mediaforge.finance import service as finance
from mediaforge.jobs.context import Canceled, LeaseLost, NeedsReview, Services, StepContext
from mediaforge.jobs.models import Job, JobStep
from mediaforge.jobs.registry import get_job_def
from mediaforge.media.ports import PermanentProviderError, RetryableProviderError
from mediaforge.platform.clock import utcnow
from mediaforge.platform.db import Database
from mediaforge.platform.errors import BudgetDenied, DomainError, InvalidTransition, NotFound
from mediaforge.platform.ids import new_id
from mediaforge.workflow.machines import JOB, STEP
from mediaforge.workflow.service import record_creation, transition

log = logging.getLogger("mediaforge.jobs")

ACTIVE_JOB = ("QUEUED", "RUNNING", "CANCEL_REQUESTED")
TERMINAL_STEP = ("done", "failed", "canceled")


def problem(code: str, detail: str, retryable: bool = False) -> dict[str, Any]:
    return {"code": code, "detail": detail[:2000], "retryable": retryable}


# ---- API-side operations ---------------------------------------------------------------------------------


def enqueue(
    session: Session,
    owner_id: str,
    kind: str,
    payload: dict[str, Any],
    *,
    actor: str,
    subject_id: str | None = None,
    simulated: bool = False,
    correlation_id: str | None = None,
) -> Job:
    jd = get_job_def(kind)
    job = Job(
        owner_id=owner_id,
        kind=kind,
        payload=payload,
        subject_type=jd.subject_type,
        subject_id=subject_id,
        correlation_id=correlation_id or new_id(),
        simulated=simulated,
    )
    session.add(job)
    session.flush()
    record_creation(session, job, JOB, actor=actor, correlation_id=job.correlation_id)
    for i, sd in enumerate(jd.steps):
        session.add(
            JobStep(
                owner_id=owner_id,
                job_id=job.id,
                name=sd.name,
                order=i,
                step_class=sd.step_class,
                max_attempts=sd.max_attempts,
            )
        )
    session.flush()
    return job


def get_job(session: Session, owner_id: str, job_id: str) -> Job:
    job = session.get(Job, job_id)
    if job is None or job.owner_id != owner_id:
        raise NotFound(f"Job {job_id} not found")
    return job


def steps_of(session: Session, job_id: str) -> list[JobStep]:
    return list(session.scalars(select(JobStep).where(JobStep.job_id == job_id).order_by(JobStep.order)))


def _finalize_cancel(session: Session, job: Job, actor: str, reason: str) -> None:
    for st in steps_of(session, job.id):
        if st.status not in TERMINAL_STEP:
            if st.status == "running":
                st.lease_owner = None
            transition(session, st, STEP, "canceled", actor=actor, reason=reason, correlation_id=job.correlation_id)
        finance.release(session, f"{job.id}:{st.name}")
    transition(session, job, JOB, "CANCELED", actor=actor, reason=reason, correlation_id=job.correlation_id)


def request_cancel(session: Session, owner_id: str, job_id: str, actor: str) -> Job:
    job = get_job(session, owner_id, job_id)
    if job.status in ("QUEUED", "WAITING_BUDGET", "NEEDS_REVIEW"):
        _finalize_cancel(session, job, actor, "canceled by owner")
    elif job.status in ("RUNNING", "WAITING_PROVIDER"):
        transition(
            session,
            job,
            JOB,
            "CANCEL_REQUESTED",
            actor=actor,
            reason="cancel requested by owner",
            correlation_id=job.correlation_id,
        )
    elif job.status == "CANCEL_REQUESTED":
        pass  # idempotent
    else:
        raise InvalidTransition(f"Job is {job.status}; nothing to cancel", allowed=[])
    return job


def resume(session: Session, owner_id: str, job_id: str, actor: str, reason: str) -> Job:
    """Owner resumes a job waiting for budget or review. The blocked step becomes runnable again."""
    job = get_job(session, owner_id, job_id)
    if job.status not in ("WAITING_BUDGET", "NEEDS_REVIEW"):
        raise InvalidTransition(
            f"Job is {job.status}; only WAITING_BUDGET or NEEDS_REVIEW can resume",
            allowed=sorted(JOB.allowed(job.status)),
        )
    for st in steps_of(session, job.id):
        if st.status in ("waiting_budget", "needs_review"):
            if st.status == "needs_review":
                # owner accepts the risk of a duplicate charge: drop the "submitting" marker
                ck = dict(st.checkpoint or {})
                ck.pop("phase", None)
                ck["owner_resolution"] = reason
                st.checkpoint = ck
            transition(session, st, STEP, "pending", actor=actor, reason=reason, correlation_id=job.correlation_id)
            st.next_attempt_at = None
    transition(session, job, JOB, "RUNNING", actor=actor, reason=reason, correlation_id=job.correlation_id)
    return job


# ---- worker ----------------------------------------------------------------------------------------------


class Worker:
    def __init__(self, db: Database, services: Services, worker_id: str | None = None) -> None:
        self.db = db
        self.services = services
        self.settings = services.settings
        self.worker_id = worker_id or self.settings.worker_id or f"{socket.gethostname()}:{os.getpid()}"
        self.lease = timedelta(seconds=self.settings.worker_lease_s)

    @property
    def actor(self) -> str:
        return f"worker:{self.worker_id}"

    def run_forever(self, stop: threading.Event | None = None) -> None:
        stop = stop or threading.Event()
        log.info("worker started", extra={"step": self.worker_id})
        while not stop.is_set():
            try:
                did = self.run_once()
            except Exception:
                log.exception("worker loop error")
                did = False
            if not did:
                stop.wait(self.settings.worker_poll_interval_s)

    def run_until_idle(self, max_iterations: int = 1000) -> int:
        n = 0
        while n < max_iterations and self.run_once():
            n += 1
        return n

    # -- claiming --------------------------------------------------------------------------------------

    def _first_open_order(self, s: Session, job_id: str) -> int | None:
        v = s.scalar(
            select(func.min(JobStep.order)).where(JobStep.job_id == job_id, JobStep.status.not_in(TERMINAL_STEP))
        )
        return None if v is None else int(v)

    def claim(self) -> str | None:
        now = utcnow()
        with self.db.session() as s:
            q = (
                select(JobStep, Job)
                .join(Job, Job.id == JobStep.job_id)
                .where(Job.status.in_(ACTIVE_JOB))
                .where(JobStep.status.in_(("pending", "retry_wait", "running")))
                .order_by(Job.created_at, JobStep.order)
                .limit(50)
            )
            if not self.db.is_sqlite:
                q = q.with_for_update(skip_locked=True, of=JobStep)
            for step, job in s.execute(q).all():
                if step.status == "running" and step.lease_until and step.lease_until > now:
                    continue
                if step.status == "retry_wait" and step.next_attempt_at and step.next_attempt_at > now:
                    continue
                if self._first_open_order(s, job.id) != step.order:
                    continue
                if job.status == "CANCEL_REQUESTED":
                    _finalize_cancel(s, job, self.actor, "cancel requested")
                    continue
                reclaimed = step.status == "running"
                transition(
                    s,
                    step,
                    STEP,
                    "running",
                    actor=self.actor,
                    reason="lease expired; reclaimed" if reclaimed else "claimed",
                    correlation_id=job.correlation_id,
                )
                step.attempts += 1
                step.lease_owner = self.worker_id
                step.lease_until = now + self.lease
                step.started_at = step.started_at or now
                if job.status == "QUEUED":
                    transition(s, job, JOB, "RUNNING", actor=self.actor, correlation_id=job.correlation_id)
                return step.id
        return None

    # -- execution -------------------------------------------------------------------------------------

    def run_once(self) -> bool:
        step_id = self.claim()
        if step_id is None:
            return False
        self._execute(step_id)
        return True

    def _heartbeat(self, step_id: str, stop: threading.Event) -> None:
        interval = max(0.2, self.settings.worker_lease_s / 3)
        while not stop.wait(interval):
            try:
                with self.db.session() as s:
                    st = s.get(JobStep, step_id)
                    if st is None or st.lease_owner != self.worker_id or st.status != "running":
                        return
                    st.lease_until = utcnow() + self.lease
            except Exception:
                log.exception("heartbeat failed")

    def _execute(self, step_id: str) -> None:
        with self.db.session() as s:
            step = s.get(JobStep, step_id)
            assert step is not None
            job = s.get(Job, step.job_id)
            assert job is not None
            previous = {
                p.name: dict((p.checkpoint or {}).get("output", {})) for p in steps_of(s, job.id) if p.status == "done"
            }
            ctx = StepContext(self.db, self.services, job, step, self.worker_id, previous)
            jd = get_job_def(job.kind)
        sd = next(x for x in jd.steps if x.name == ctx.step_name)
        stop = threading.Event()
        hb = threading.Thread(target=self._heartbeat, args=(step_id, stop), daemon=True)
        hb.start()
        try:
            output = sd.handler(ctx)
            self._complete(ctx, output)
        except Canceled:
            with self.db.session() as s:
                _finalize_cancel(s, s.get(Job, ctx.job_id), self.actor, "canceled during step")  # type: ignore[arg-type]
        except BudgetDenied as e:
            self._block(ctx, "waiting_budget", "WAITING_BUDGET", problem(e.code, e.detail))
        except NeedsReview as e:
            self._block(ctx, "needs_review", "NEEDS_REVIEW", problem("NEEDS_REVIEW", str(e)))
        except RetryableProviderError as e:
            self._retry_or_fail(ctx, problem("PROVIDER_RETRYABLE", str(e), True))
        except LeaseLost:
            log.warning("lease lost; abandoning step", extra={"step": step_id})
        except (PermanentProviderError, DomainError) as e:
            code = getattr(e, "code", "PROVIDER_PERMANENT")
            self._fail(ctx, problem(code, str(e)))
        except Exception as e:  # unknown errors are treated as permanent (never risk duplicate spend)
            log.exception("step crashed", extra={"step": step_id})
            self._fail(ctx, problem("INTERNAL_ERROR", f"{type(e).__name__}: {e}"))
        finally:
            stop.set()

    def _complete(self, ctx: StepContext, output: dict[str, Any]) -> None:
        with self.db.session() as s:
            step = ctx.load_step(s)
            job = s.get(Job, ctx.job_id)
            assert job is not None
            ck = dict(step.checkpoint or {})
            ck["output"] = output
            step.checkpoint = ck
            step.finished_at = utcnow()
            step.lease_owner = None
            step.error = None
            transition(s, step, STEP, "done", actor=self.actor, correlation_id=job.correlation_id)
            if self._first_open_order(s, job.id) is None:
                job.result = {**(job.result or {}), **output}
                transition(s, job, JOB, "SUCCEEDED", actor=self.actor, correlation_id=job.correlation_id)
            else:
                job.result = {**(job.result or {}), **output}

    def _block(self, ctx: StepContext, step_status: str, job_status: str, err: dict[str, Any]) -> None:
        with self.db.session() as s:
            step = ctx.load_step(s)
            job = s.get(Job, ctx.job_id)
            assert job is not None
            step.error = err
            step.lease_owner = None
            transition(
                s, step, STEP, step_status, actor=self.actor, reason=err["detail"], correlation_id=job.correlation_id
            )
            job.error = err
            if job.status == "CANCEL_REQUESTED":
                _finalize_cancel(s, job, self.actor, "cancel requested while blocked")
            else:
                transition(
                    s, job, JOB, job_status, actor=self.actor, reason=err["detail"], correlation_id=job.correlation_id
                )

    def _retry_or_fail(self, ctx: StepContext, err: dict[str, Any]) -> None:
        with self.db.session() as s:
            step = ctx.load_step(s)
            if step.attempts >= step.max_attempts:
                pass
            else:
                base = self.settings.retry_base_s * (2 ** (step.attempts - 1))
                delay = min(self.settings.retry_max_s, base) * (0.5 + random.random() / 2)  # noqa: S311
                step.error = err
                step.lease_owner = None
                step.next_attempt_at = utcnow() + timedelta(seconds=delay)
                transition(
                    s,
                    step,
                    STEP,
                    "retry_wait",
                    actor=self.actor,
                    reason=err["detail"],
                    evidence={"attempt": step.attempts, "delay_s": round(delay, 2)},
                )
                return
        self._fail(ctx, {**err, "detail": f"{err['detail']} (attempts exhausted)"})

    def _fail(self, ctx: StepContext, err: dict[str, Any]) -> None:
        with self.db.session() as s:
            step = ctx.load_step(s)
            job = s.get(Job, ctx.job_id)
            assert job is not None
            step.error = err
            step.lease_owner = None
            step.finished_at = utcnow()
            transition(
                s, step, STEP, "failed", actor=self.actor, reason=err["detail"], correlation_id=job.correlation_id
            )
            finance.release(s, f"{job.id}:{step.name}")
            job.error = err
            target = "FAILED"
            transition(s, job, JOB, target, actor=self.actor, reason=err["detail"], correlation_id=job.correlation_id)


def wait_for(
    db: Database, job_id: str, terminal: tuple[str, ...] = ("SUCCEEDED", "FAILED", "CANCELED"), timeout_s: float = 30.0
) -> Job:
    """Test/CLI helper: poll until the job reaches one of ``terminal`` states."""
    deadline = time.monotonic() + timeout_s
    while True:
        with db.session() as s:
            job = s.get(Job, job_id)
            assert job is not None
            if job.status in terminal:
                return job
        if time.monotonic() > deadline:
            raise TimeoutError(f"job {job_id} still {job.status}")
        time.sleep(0.1)
