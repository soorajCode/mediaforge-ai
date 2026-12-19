"""Topic backlog: creation with duplicate detection, evidence, explainable scoring and overrides."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from mediaforge.catalog.service import get_brand
from mediaforge.discovery.models import Evidence, ScoreCard, Topic, TopicSimilarity
from mediaforge.discovery.scoring import COMPONENTS, EvidenceInput, derive_components, score
from mediaforge.media.ports import Embedder, embedding_from_bytes, embedding_to_bytes
from mediaforge.platform.errors import NotFound, ValidationFailed
from mediaforge.platform.text import normalize_title
from mediaforge.workflow.machines import TOPIC
from mediaforge.workflow.service import record_creation, transition

EVIDENCE_KINDS = {"wikipedia_pageviews", "youtube_competition", "manual", "llm_estimate"}
QUALITIES = {"actual", "estimated", "manual"}


@dataclass(frozen=True)
class DedupeConfig:
    embedder: Embedder
    semantic_threshold: float
    near_exact_threshold: float = 92.0


@dataclass(frozen=True)
class Match:
    topic_id: str
    similarity: float
    match: str


def classify_pair(norm_a: str, norm_b: str, semantic: float, cfg: DedupeConfig) -> Match | None:
    """Decide whether two normalized titles are duplicates. ``Match.topic_id`` is left empty."""
    if norm_a == norm_b:
        return Match("", 1.0, "exact")
    ratio = fuzz.token_sort_ratio(norm_a, norm_b)
    if ratio >= cfg.near_exact_threshold:
        return Match("", round(ratio / 100, 3), "near_exact")
    if semantic >= cfg.semantic_threshold:
        return Match("", round(semantic, 3), "semantic")
    return None


def find_matches(
    session: Session,
    owner_id: str,
    brand_id: str,
    title: str,
    vec: np.ndarray,
    cfg: DedupeConfig,
    exclude_id: str | None = None,
) -> tuple[list[Match], float | None]:
    """Compare against all of the brand's topics (any status). Returns matches and max similarity."""
    norm = normalize_title(title)
    others = list(session.scalars(select(Topic).where(Topic.owner_id == owner_id, Topic.brand_id == brand_id)))
    matches: list[Match] = []
    max_sim: float | None = None
    for o in others:
        if o.id == exclude_id:
            continue
        sem = 0.0
        if o.embedding is not None:
            sem = float(np.dot(vec, embedding_from_bytes(o.embedding)))
        max_sim = sem if max_sim is None else max(max_sim, sem)
        m = classify_pair(o.normalized_title, norm, sem, cfg)
        if m is not None:
            matches.append(Match(o.id, m.similarity, m.match))
    rank = {"exact": 0, "near_exact": 1, "semantic": 2}
    matches.sort(key=lambda m: (rank[m.match], -m.similarity))
    return matches, (None if not others else max_sim)


def _evidence_inputs(session: Session, topic_id: str) -> list[EvidenceInput]:
    rows = session.scalars(select(Evidence).where(Evidence.topic_id == topic_id).order_by(Evidence.observed_at))
    return [EvidenceInput(e.kind, e.value, e.component, e.quality) for e in rows]


def current_score(session: Session, topic_id: str) -> ScoreCard | None:
    return session.scalar(
        select(ScoreCard)
        .where(ScoreCard.topic_id == topic_id)
        .order_by(ScoreCard.created_at.desc(), ScoreCard.id.desc())
        .limit(1)
    )


def rescore(session: Session, topic: Topic, weights: dict[str, float], max_similarity: float | None) -> ScoreCard:
    comps, sources = derive_components(_evidence_inputs(session, topic.id), max_similarity)
    s = score(comps, weights, sources)
    prev = current_score(session, topic.id)
    card = ScoreCard(
        owner_id=topic.owner_id,
        topic_id=topic.id,
        weights=s.weights,
        components={"values": s.components, "sources": s.sources},
        total=s.total,
        coverage=s.coverage,
        explanation=s.explanation,
        # an owner override survives automatic rescoring until the owner clears it
        override_total=prev.override_total if prev else None,
        override_reason=prev.override_reason if prev else None,
        override_by=prev.override_by if prev else None,
    )
    session.add(card)
    session.flush()
    return card


def _validate_evidence(item: dict[str, Any]) -> None:
    if item.get("kind") not in EVIDENCE_KINDS:
        raise ValidationFailed(f"Unknown evidence kind {item.get('kind')!r}")
    if item.get("quality") not in QUALITIES:
        raise ValidationFailed("quality must be actual, estimated or manual")
    if item["kind"] in ("manual", "llm_estimate"):
        if item.get("component") not in COMPONENTS:
            raise ValidationFailed(f"{item['kind']} evidence needs a component from {list(COMPONENTS)}")
        v = item.get("value")
        if v is not None and not 0 <= v <= 100:
            raise ValidationFailed("Component judgments must be between 0 and 100")
    if item["kind"] == "llm_estimate" and item.get("quality") != "estimated":
        raise ValidationFailed("LLM-produced evidence must be labeled quality=estimated")


def create_topic(
    session: Session,
    owner_id: str,
    brand_id: str,
    *,
    title: str,
    angle: str | None,
    pillar: str | None,
    evidence: list[dict[str, Any]],
    origin: str,
    actor: str,
    cfg: DedupeConfig,
    correlation_id: str | None = None,
) -> Topic:
    brand = get_brand(session, owner_id, brand_id)
    title = title.strip()
    if not title:
        raise ValidationFailed("title is required")
    for item in evidence:
        _validate_evidence(item)
    vec = cfg.embedder.embed([f"{title}. {angle or ''}".strip()])[0]
    matches, max_sim = find_matches(session, owner_id, brand_id, title, vec, cfg)
    topic = Topic(
        owner_id=owner_id,
        brand_id=brand_id,
        title=title,
        normalized_title=normalize_title(title),
        angle=angle,
        pillar=pillar,
        origin=origin,
        embedding=embedding_to_bytes(vec),
        embedding_model=cfg.embedder.id,
    )
    session.add(topic)
    session.flush()
    record_creation(session, topic, TOPIC, actor=actor, correlation_id=correlation_id)
    for m in matches[:10]:
        session.add(
            TopicSimilarity(
                owner_id=owner_id, topic_id=topic.id, other_topic_id=m.topic_id, similarity=m.similarity, match=m.match
            )
        )
    for item in evidence:
        session.add(Evidence(owner_id=owner_id, topic_id=topic.id, **_evidence_fields(item)))
    session.flush()
    if matches:
        topic.duplicate_of_id = matches[0].topic_id
        transition(
            session,
            topic,
            TOPIC,
            "duplicate",
            actor="system:dedupe",
            reason=f"{matches[0].match} match ({matches[0].similarity:g}) with {matches[0].topic_id}",
            evidence={"matches": [m.__dict__ for m in matches[:5]]},
            correlation_id=correlation_id,
        )
    rescore(session, topic, brand.score_weights, max_sim)
    return topic


def _evidence_fields(item: dict[str, Any]) -> dict[str, Any]:
    keys = ("kind", "component", "value", "unit", "window", "source_url", "quality", "note")
    return {k: item.get(k) for k in keys}


def add_evidence(
    session: Session, owner_id: str, topic_id: str, items: list[dict[str, Any]], cfg: DedupeConfig
) -> ScoreCard:
    topic = get_topic(session, owner_id, topic_id)
    for item in items:
        _validate_evidence(item)
        session.add(Evidence(owner_id=owner_id, topic_id=topic.id, **_evidence_fields(item)))
    session.flush()
    return rescore_topic(session, owner_id, topic, cfg)


def rescore_topic(session: Session, owner_id: str, topic: Topic, cfg: DedupeConfig) -> ScoreCard:
    brand = get_brand(session, owner_id, topic.brand_id)
    vec = embedding_from_bytes(topic.embedding) if topic.embedding else cfg.embedder.embed([topic.title])[0]
    _, max_sim = find_matches(session, owner_id, topic.brand_id, topic.title, vec, cfg, exclude_id=topic.id)
    return rescore(session, topic, brand.score_weights, max_sim)


def get_topic(session: Session, owner_id: str, topic_id: str) -> Topic:
    t = session.get(Topic, topic_id)
    if t is None or t.owner_id != owner_id:
        raise NotFound(f"Topic {topic_id} not found")
    return t


def override_score(
    session: Session, owner_id: str, topic_id: str, total: float | None, reason: str, actor: str
) -> ScoreCard:
    topic = get_topic(session, owner_id, topic_id)
    prev = current_score(session, topic.id)
    if prev is None:
        raise ValidationFailed("Topic has no score yet")
    if total is not None and not 0 <= total <= 100:
        raise ValidationFailed("override total must be 0-100")
    if len(reason.strip()) < 5:
        raise ValidationFailed("An override needs a reason (at least 5 characters)")
    card = ScoreCard(
        owner_id=owner_id,
        topic_id=topic.id,
        weights=prev.weights,
        components=prev.components,
        total=prev.total,
        coverage=prev.coverage,
        explanation=prev.explanation,
        override_total=total,
        override_reason=reason.strip(),
        override_by=actor,
    )
    session.add(card)
    session.flush()
    return card


def effective_total(card: ScoreCard | None) -> float:
    if card is None:
        return -1.0
    return card.override_total if card.override_total is not None else card.total


def list_topics(
    session: Session, owner_id: str, brand_id: str, *, include_duplicates: bool, status: str | None = None
) -> list[tuple[Topic, ScoreCard | None]]:
    get_brand(session, owner_id, brand_id)
    q = select(Topic).where(Topic.owner_id == owner_id, Topic.brand_id == brand_id)
    if status:
        q = q.where(Topic.status == status)
    elif not include_duplicates:
        q = q.where(Topic.status.not_in(["duplicate", "archived"]))
    topics = list(session.scalars(q))
    rows = [(t, current_score(session, t.id)) for t in topics]
    rows.sort(key=lambda r: (-effective_total(r[1]), -(r[1].coverage if r[1] else 0), r[0].id))
    return rows


def similar_topics(session: Session, topic_id: str) -> list[TopicSimilarity]:
    return list(session.scalars(select(TopicSimilarity).where(TopicSimilarity.topic_id == topic_id)))


def evidence_for(session: Session, topic_id: str) -> list[Evidence]:
    return list(session.scalars(select(Evidence).where(Evidence.topic_id == topic_id).order_by(Evidence.observed_at)))


def transition_topic(
    session: Session, owner_id: str, topic_id: str, to: str, expected_version: int, reason: str | None, actor: str
) -> Topic:
    topic = get_topic(session, owner_id, topic_id)
    if to == "produced":
        raise ValidationFailed("'produced' is set by project creation (Increment 2), not directly")
    transition(session, topic, TOPIC, to, actor=actor, reason=reason, expected_version=expected_version)
    if to == "candidate":
        topic.duplicate_of_id = None
    return topic
