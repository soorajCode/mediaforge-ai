from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from mediaforge.platform.clock import utcnow
from mediaforge.platform.db import Base, CreatedMixin, IdMixin, TimestampMixin, UTCDateTime


class Budget(IdMixin, TimestampMixin, Base):
    """Monthly cap for a scope. scope_type: global | brand (project/scene caps arrive with Increment 2/3)."""

    __tablename__ = "budget"
    __table_args__ = (UniqueConstraint("owner_id", "scope_type", "scope_id", "period"),)
    owner_id: Mapped[str] = mapped_column(ForeignKey("owner.id"), index=True)
    scope_type: Mapped[str] = mapped_column(String(10))
    scope_id: Mapped[str] = mapped_column(String(26), default="")  # "" for global (portable unique key)
    period: Mapped[str] = mapped_column(String(7))  # YYYY-MM in the owner's timezone
    cap_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))


class KillSwitch(IdMixin, TimestampMixin, Base):
    __tablename__ = "kill_switch"
    __table_args__ = (UniqueConstraint("owner_id", "scope_type", "scope_id"),)
    owner_id: Mapped[str] = mapped_column(ForeignKey("owner.id"), index=True)
    scope_type: Mapped[str] = mapped_column(String(10))
    scope_id: Mapped[str] = mapped_column(String(26), default="")
    enabled: Mapped[bool] = mapped_column(default=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class BudgetReservation(IdMixin, TimestampMixin, Base):
    """A hold against one budget. A paid step holds one reservation per applicable budget (a group)."""

    __tablename__ = "budget_reservation"
    __table_args__ = (Index("ix_reservation_budget_status", "budget_id", "status"),)
    owner_id: Mapped[str] = mapped_column(ForeignKey("owner.id"), index=True)
    budget_id: Mapped[str] = mapped_column(ForeignKey("budget.id"))
    group_key: Mapped[str] = mapped_column(String(80), index=True)
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    settled_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="held")  # held | settled | released


class CostEvent(IdMixin, CreatedMixin, Base):
    """Actual spend. Money in reporting currency minor units, plus the original currency and FX used."""

    __tablename__ = "cost_event"
    owner_id: Mapped[str] = mapped_column(ForeignKey("owner.id"), index=True)
    group_key: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    brand_id: Mapped[str | None] = mapped_column(String(26), nullable=True)
    period: Mapped[str] = mapped_column(String(7))
    provider: Mapped[str] = mapped_column(String(60))
    capability: Mapped[str] = mapped_column(String(30))
    units: Mapped[str | None] = mapped_column(String(40), nullable=True)
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    original_amount_minor: Mapped[int] = mapped_column(BigInteger)
    original_currency: Mapped[str] = mapped_column(String(3))
    fx_rate: Mapped[str] = mapped_column(String(32))
    tax_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    status: Mapped[str] = mapped_column(String(10), default="accrued")
    category: Mapped[str] = mapped_column(String(30), default="ai_api")
    simulated: Mapped[bool] = mapped_column(default=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
