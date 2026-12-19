"""ORM -> DTO conversion."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from mediaforge.api import schemas as S
from mediaforge.catalog.models import Brand, CapabilityProfile, DestinationAccount
from mediaforge.catalog.service import is_stale
from mediaforge.discovery import service as disc
from mediaforge.discovery.models import Evidence, ScoreCard, Topic
from mediaforge.jobs.models import Job
from mediaforge.jobs.runner import steps_of
from mediaforge.workflow.machines import JOB, TOPIC

API = "/api/v1"


def brand(b: Brand) -> dict[str, Any]:
    return S.Brand(
        id=b.id,
        name=b.name,
        niche=b.niche,
        audience=b.audience,
        languages=b.languages,
        pillars=b.pillars,
        tone=b.tone,
        timezone=b.timezone,
        editorial_policy=b.editorial_policy,
        score_weights=b.score_weights,
        paused=b.paused,
        created_at=b.created_at,
    ).model_dump(mode="json")


def profile(p: CapabilityProfile) -> dict[str, Any]:
    return S.CapabilityProfile(
        id=p.id,
        platform=p.platform,
        version=p.version,
        verified_at=p.verified_at,
        verified_by=p.verified_by,
        doc_urls=p.doc_urls,
        spec=p.spec,
        notes=p.notes,
        stale=is_stale(p),
    ).model_dump(mode="json")


def account(session: Session, a: DestinationAccount) -> dict[str, Any]:
    ref = None
    if a.capability_profile_id:
        p = session.get(CapabilityProfile, a.capability_profile_id)
        if p:
            ref = S.CapabilityProfileRef(id=p.id, version=p.version, verified_at=p.verified_at, stale=is_stale(p))
    return S.DestinationAccount(
        id=a.id,
        brand_id=a.brand_id,
        platform=a.platform,
        handle=a.handle,
        connection_mode=a.connection_mode,
        connection_health=a.connection_health,
        paused=a.paused,
        capability_profile=ref,
    ).model_dump(mode="json")


def score_card(c: ScoreCard | None) -> S.ScoreCard | None:
    if c is None:
        return None
    return S.ScoreCard(
        id=c.id,
        weights=c.weights,
        components=c.components.get("values", {}),
        component_sources=c.components.get("sources", {}),
        total=c.total,
        coverage=c.coverage,
        effective_total=disc.effective_total(c),
        explanation=c.explanation,
        override_total=c.override_total,
        override_reason=c.override_reason,
        override_by=c.override_by,
        created_at=c.created_at,
    )


def _topic_fields(session: Session, t: Topic, card: ScoreCard | None) -> dict[str, Any]:
    sims = [
        S.SimilarTopic(topic_id=x.other_topic_id, similarity=x.similarity, match=x.match)  # type: ignore[arg-type]
        for x in disc.similar_topics(session, t.id)
    ]
    return dict(
        id=t.id,
        brand_id=t.brand_id,
        title=t.title,
        angle=t.angle,
        pillar=t.pillar,
        origin=t.origin,
        status=t.status,
        version=t.version,
        duplicate_of_id=t.duplicate_of_id,
        score=score_card(card),
        similar_topics=sims,
        allowed_transitions=sorted(TOPIC.allowed(t.status) - {"produced"}),
        created_at=t.created_at,
    )


def topic(session: Session, t: Topic, card: ScoreCard | None = None) -> dict[str, Any]:
    card = card if card is not None else disc.current_score(session, t.id)
    return S.Topic(**_topic_fields(session, t, card)).model_dump(mode="json")


def evidence(e: Evidence) -> S.EvidenceOut:
    return S.EvidenceOut(
        id=e.id,
        kind=e.kind,
        component=e.component,
        value=e.value,
        unit=e.unit,
        window=e.window,
        source_url=e.source_url,
        quality=e.quality,
        note=e.note,
        observed_at=e.observed_at,
    )


def topic_detail(session: Session, t: Topic) -> dict[str, Any]:
    fields = _topic_fields(session, t, disc.current_score(session, t.id))
    return S.TopicDetail(**fields, evidence=[evidence(e) for e in disc.evidence_for(session, t.id)]).model_dump(
        mode="json"
    )


def job(session: Session, j: Job) -> dict[str, Any]:
    stages = [
        S.JobStage(name=s.name, status=s.status, attempts=s.attempts, error=s.error) for s in steps_of(session, j.id)
    ]
    actions = []
    if j.status in ("QUEUED", "RUNNING", "WAITING_PROVIDER", "WAITING_BUDGET", "NEEDS_REVIEW"):
        actions.append("cancel")
    if j.status in ("WAITING_BUDGET", "NEEDS_REVIEW"):
        actions.append("resume")
    return S.Job(
        id=j.id,
        kind=j.kind,
        status=j.status,
        status_url=f"{API}/jobs/{j.id}",  # type: ignore[arg-type]
        subject_type=j.subject_type,
        subject_id=j.subject_id,
        stages=stages,
        result=j.result,
        error=j.error,
        simulated=j.simulated,
        allowed_actions=actions,
        correlation_id=j.correlation_id,
        created_at=j.created_at,
        updated_at=j.updated_at,
    ).model_dump(mode="json")


assert "RUNNING" in JOB.states
