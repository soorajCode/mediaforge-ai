from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Float, ForeignKey, Index, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from mediaforge.platform.clock import utcnow
from mediaforge.platform.db import Base, CreatedMixin, IdMixin, TimestampMixin, UTCDateTime


class Topic(IdMixin, TimestampMixin, Base):
    __tablename__ = "topic"
    __table_args__ = (Index("ix_topic_brand_norm", "brand_id", "normalized_title"),)
    owner_id: Mapped[str] = mapped_column(ForeignKey("owner.id"), index=True)
    brand_id: Mapped[str] = mapped_column(ForeignKey("brand.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    normalized_title: Mapped[str] = mapped_column(String(300))
    angle: Mapped[str | None] = mapped_column(Text, nullable=True)
    pillar: Mapped[str | None] = mapped_column(String(120), nullable=True)
    origin: Mapped[str] = mapped_column(String(20), default="manual")  # manual | llm_angles | import
    status: Mapped[str] = mapped_column(String(20), default="candidate")
    version: Mapped[int] = mapped_column(default=0)
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    duplicate_of_id: Mapped[str | None] = mapped_column(String(26), nullable=True)


class Evidence(IdMixin, Base):
    """One observation supporting a topic. ``value`` NULL means unknown; it is never replaced by zero."""

    __tablename__ = "evidence"
    owner_id: Mapped[str] = mapped_column(ForeignKey("owner.id"), index=True)
    topic_id: Mapped[str] = mapped_column(ForeignKey("topic.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # wikipedia_pageviews | youtube_competition | manual | llm_estimate
    component: Mapped[str | None] = mapped_column(String(30), nullable=True)  # for manual/llm 0-100 judgments
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    window: Mapped[str | None] = mapped_column(String(60), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    quality: Mapped[str] = mapped_column(String(10))  # actual | estimated | manual
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class ScoreCard(IdMixin, CreatedMixin, Base):
    """Insert-only. The newest card for a topic is current; history is kept for explainability."""

    __tablename__ = "score_card"
    owner_id: Mapped[str] = mapped_column(ForeignKey("owner.id"), index=True)
    topic_id: Mapped[str] = mapped_column(ForeignKey("topic.id"), index=True)
    weights: Mapped[dict[str, float]] = mapped_column(JSON)
    components: Mapped[dict[str, Any]] = mapped_column(JSON)
    total: Mapped[float] = mapped_column(Float)
    coverage: Mapped[float] = mapped_column(Float)
    explanation: Mapped[str] = mapped_column(Text)
    override_total: Mapped[float | None] = mapped_column(Float, nullable=True)
    override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    override_by: Mapped[str | None] = mapped_column(String(100), nullable=True)


class TopicSimilarity(IdMixin, CreatedMixin, Base):
    __tablename__ = "topic_similarity"
    owner_id: Mapped[str] = mapped_column(ForeignKey("owner.id"), index=True)
    topic_id: Mapped[str] = mapped_column(ForeignKey("topic.id"), index=True)
    other_topic_id: Mapped[str] = mapped_column(ForeignKey("topic.id"))
    similarity: Mapped[float] = mapped_column(Float)
    match: Mapped[str] = mapped_column(String(12))  # exact | near_exact | semantic
