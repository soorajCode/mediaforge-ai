from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from sqlalchemy import select

from mediaforge.api import schemas as S
from mediaforge.api import views
from mediaforge.api.deps import IdemDep, PrincipalDep, SessionDep
from mediaforge.api.routers.catalog import ERRORS
from mediaforge.jobs import runner
from mediaforge.jobs.models import Job
from mediaforge.workflow.models import AuditEvent

router = APIRouter(tags=["Jobs"])


@router.get("/jobs", response_model=S.JobPage, operation_id="listJobs", responses=ERRORS)
def list_jobs(
    session: SessionDep,
    p: PrincipalDep,
    cursor: str | None = None,
    status: S.JobStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> dict[str, Any]:
    q = select(Job).where(Job.owner_id == p.owner_id).order_by(Job.id.desc()).limit(limit + 1)
    if cursor:
        q = q.where(Job.id < cursor)
    if status:
        q = q.where(Job.status == status)
    items = list(session.scalars(q))
    nxt = items[limit - 1].id if len(items) > limit else None
    return {"items": [views.job(session, j) for j in items[:limit]], "page": {"next_cursor": nxt}}


@router.get("/jobs/{job_id}", response_model=S.Job, operation_id="getJob", responses=ERRORS)
def get_job(job_id: str, session: SessionDep, p: PrincipalDep) -> dict[str, Any]:
    return views.job(session, runner.get_job(session, p.owner_id, job_id))


@router.post("/jobs/{job_id}/cancel", status_code=202, response_model=S.Job, operation_id="cancelJob", responses=ERRORS)
def cancel_job(job_id: str, idem: IdemDep) -> JSONResponse:
    """Queued/blocked jobs cancel immediately; running jobs move to CANCEL_REQUESTED and stop at the next
    safe point. Unspent budget holds are released; completed paid work stays charged."""

    def do() -> tuple[int, Any]:
        j = runner.request_cancel(idem.session, idem.principal.owner_id, job_id, idem.principal.actor)
        return 202, views.job(idem.session, j)

    return idem.run({}, do, location=f"/api/v1/jobs/{job_id}")


@router.post("/jobs/{job_id}/resume", status_code=202, response_model=S.Job, operation_id="resumeJob", responses=ERRORS)
def resume_job(job_id: str, body: S.JobResume, idem: IdemDep) -> JSONResponse:
    """Resume a job in WAITING_BUDGET (after raising a budget) or NEEDS_REVIEW (owner accepts the risk)."""

    def do() -> tuple[int, Any]:
        j = runner.resume(idem.session, idem.principal.owner_id, job_id, idem.principal.actor, body.reason)
        return 202, views.job(idem.session, j)

    return idem.run(body.model_dump(mode="json"), do, location=f"/api/v1/jobs/{job_id}")


@router.get(
    "/audit-events",
    response_model=list[S.AuditEventOut],
    operation_id="listAuditEvents",
    tags=["Audit"],
    responses=ERRORS,
)
def audit_events(
    session: SessionDep, p: PrincipalDep, entity_id: str | None = None, limit: Annotated[int, Query(ge=1, le=500)] = 100
) -> list[dict[str, Any]]:
    q = select(AuditEvent).where(AuditEvent.owner_id == p.owner_id)
    if entity_id:
        q = q.where(AuditEvent.entity_id == entity_id)
    rows = session.scalars(q.order_by(AuditEvent.at.desc(), AuditEvent.id.desc()).limit(limit))
    return [
        S.AuditEventOut(
            id=e.id,
            entity_type=e.entity_type,
            entity_id=e.entity_id,
            from_state=e.from_state,
            to_state=e.to_state,
            entity_version=e.entity_version,
            actor=e.actor,
            reason=e.reason,
            correlation_id=e.correlation_id,
            at=e.at,
        ).model_dump(mode="json")
        for e in rows
    ]
