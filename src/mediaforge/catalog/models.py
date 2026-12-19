from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from mediaforge.platform.db import Base, CreatedMixin, IdMixin, TimestampMixin, UTCDateTime

PLATFORMS = ("youtube", "instagram", "facebook", "pinterest", "linkedin", "threads", "x", "generic")


class Brand(IdMixin, TimestampMixin, Base):
    __tablename__ = "brand"
    owner_id: Mapped[str] = mapped_column(ForeignKey("owner.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    niche: Mapped[str] = mapped_column(Text)
    audience: Mapped[str] = mapped_column(Text)
    languages: Mapped[list[str]] = mapped_column(JSON, default=list)
    pillars: Mapped[list[str]] = mapped_column(JSON, default=list)
    tone: Mapped[str | None] = mapped_column(Text, nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")
    editorial_policy: Mapped[str | None] = mapped_column(Text, nullable=True)
    score_weights: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    paused: Mapped[bool] = mapped_column(default=False)
    version: Mapped[int] = mapped_column(default=0)


class CapabilityProfile(IdMixin, CreatedMixin, Base):
    """Versioned, dated platform facts. Platform-wide (not owner data). Unknown fields mean unsupported."""

    __tablename__ = "capability_profile"
    __table_args__ = (UniqueConstraint("platform", "version"),)
    platform: Mapped[str] = mapped_column(String(20))
    version: Mapped[str] = mapped_column(String(40))
    verified_at: Mapped[datetime] = mapped_column(UTCDateTime())
    verified_by: Mapped[str] = mapped_column(String(100))
    doc_urls: Mapped[list[str]] = mapped_column(JSON, default=list)
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class DestinationAccount(IdMixin, TimestampMixin, Base):
    __tablename__ = "destination_account"
    __table_args__ = (UniqueConstraint("owner_id", "platform", "handle"),)
    owner_id: Mapped[str] = mapped_column(ForeignKey("owner.id"), index=True)
    brand_id: Mapped[str] = mapped_column(ForeignKey("brand.id"), index=True)
    platform: Mapped[str] = mapped_column(String(20))
    handle: Mapped[str] = mapped_column(String(200))
    connection_mode: Mapped[str] = mapped_column(String(10), default="manual")
    capability_profile_id: Mapped[str | None] = mapped_column(ForeignKey("capability_profile.id"), nullable=True)
    token_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)  # keychain key, never the token
    connection_health: Mapped[str] = mapped_column(String(20), default="not_connected")
    paused: Mapped[bool] = mapped_column(default=False)
