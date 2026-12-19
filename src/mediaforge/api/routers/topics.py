from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from mediaforge.api import schemas as S
from mediaforge.api import views
from mediaforge.api.deps import DedupeDep, IdemDep, PrincipalDep, ServicesDep, SessionDep
from mediaforge.api.routers.catalog import ERRORS
from mediaforge.catalog.service import get_brand
from mediaforge.discovery import service as disc
from mediaforge.jobs import runner

router = APIRouter(tags=["Topics"])


@router.get("/brands/{brand_id}/topics", response_model=S.TopicPage, operation_id="listTopics", responses=ERRORS)
def list_topics(
    brand_id: str,
    session: SessionDep,
    p: PrincipalDep,
    include_duplicates: bool = False,
    status: S.TopicStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> dict[str, Any]:
    rows = disc.list_topics(session, p.owner_id, brand_id, include_duplicates=include_duplicates, status=status)
    return {"items": [views.topic(session, t, c) for t, c in rows[:limit]], "page": {"next_cursor": None}}


@router.post(
    "/brands/{brand_id}/topics", status_code=201, response_model=S.Topic, operation_id="createTopic", responses=ERRORS
)
def create_topic(brand_id: str, body: S.TopicCreate, idem: IdemDep, dedupe: DedupeDep) -> JSONResponse:
    def do() -> tuple[int, Any]:
        t = disc.create_topic(
            idem.session,
            idem.principal.owner_id,
            brand_id,
            title=body.title,
            angle=body.angle,
            pillar=body.pillar,
            evidence=[e.model_dump() for e in body.evidence],
            origin="manual",
            actor=idem.principal.actor,
            cfg=dedupe,
        )
        return 201, views.topic(idem.session, t)

    return idem.run(body.model_dump(mode="json"), do)


@router.get("/topics/{topic_id}", response_model=S.TopicDetail, operation_id="getTopic", responses=ERRORS)
def get_topic(topic_id: str, session: SessionDep, p: PrincipalDep) -> dict[str, Any]:
    return views.topic_detail(session, disc.get_topic(session, p.owner_id, topic_id))


@router.post(
    "/topics/{topic_id}/evidence", response_model=S.TopicDetail, operation_id="addTopicEvidence", responses=ERRORS
)
def add_evidence(topic_id: str, body: S.EvidenceAdd, idem: IdemDep, dedupe: DedupeDep) -> JSONResponse:
    def do() -> tuple[int, Any]:
        disc.add_evidence(idem.session, idem.principal.owner_id, topic_id, [e.model_dump() for e in body.items], dedupe)
        return 200, views.topic_detail(idem.session, disc.get_topic(idem.session, idem.principal.owner_id, topic_id))

    return idem.run(body.model_dump(mode="json"), do)


@router.post(
    "/topics/{topic_id}/score-override", response_model=S.ScoreCard, operation_id="overrideTopicScore", responses=ERRORS
)
def override(topic_id: str, body: S.ScoreOverride, idem: IdemDep) -> JSONResponse:
    def do() -> tuple[int, Any]:
        card = disc.override_score(
            idem.session, idem.principal.owner_id, topic_id, body.total, body.reason, idem.principal.actor
        )
        out = views.score_card(card)
        assert out is not None
        return 200, out.model_dump(mode="json")

    return idem.run(body.model_dump(mode="json"), do)


@router.post("/topics/{topic_id}/transitions", response_model=S.Topic, operation_id="transitionTopic", responses=ERRORS)
def transition(topic_id: str, body: S.TopicTransition, idem: IdemDep) -> JSONResponse:
    def do() -> tuple[int, Any]:
        t = disc.transition_topic(
            idem.session,
            idem.principal.owner_id,
            topic_id,
            body.to,
            body.expected_version,
            body.reason,
            idem.principal.actor,
        )
        return 200, views.topic(idem.session, t)

    return idem.run(body.model_dump(mode="json"), do)


@router.post(
    "/brands/{brand_id}/angle-jobs",
    status_code=202,
    response_model=S.Job,
    operation_id="createAngleJob",
    tags=["Jobs"],
    responses=ERRORS | {402: ERRORS[409]},
)
def create_angle_job(brand_id: str, body: S.AngleJobCreate, idem: IdemDep, services: ServicesDep) -> JSONResponse:
    """Ask the configured LLM for new topic angles (LLM function #1). Paid in live mode; budgeted."""

    def do() -> tuple[int, Any]:
        get_brand(idem.session, idem.principal.owner_id, brand_id)
        j = runner.enqueue(
            idem.session,
            idem.principal.owner_id,
            "propose_angles",
            {"brand_id": brand_id, "count": body.count},
            actor=idem.principal.actor,
            subject_id=brand_id,
            simulated=services.llm.simulated,
        )
        return 202, views.job(idem.session, j)

    return idem.run(body.model_dump(mode="json"), do)


@router.post(
    "/topics/{topic_id}/signal-jobs",
    status_code=202,
    response_model=S.Job,
    operation_id="createSignalJob",
    tags=["Jobs"],
    responses=ERRORS,
)
def create_signal_job(topic_id: str, body: S.SignalJobCreate, idem: IdemDep, services: ServicesDep) -> JSONResponse:
    """Fetch free official demand signals (Wikipedia pageviews, YouTube competition) and rescore."""

    def do() -> tuple[int, Any]:
        disc.get_topic(idem.session, idem.principal.owner_id, topic_id)
        payload: dict[str, Any] = {"topic_id": topic_id}
        if body.wikipedia_article:
            payload["wikipedia_article"] = body.wikipedia_article
        j = runner.enqueue(
            idem.session,
            idem.principal.owner_id,
            "refresh_signals",
            payload,
            actor=idem.principal.actor,
            subject_id=topic_id,
            simulated=services.settings.mode == "mock",
        )
        return 202, views.job(idem.session, j)

    return idem.run(body.model_dump(mode="json"), do)
