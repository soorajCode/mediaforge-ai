"""Budget ledger (ADR-0009). Reserve -> call -> settle/release, atomically.

Correctness under concurrency:
- SQLite: every transaction is ``BEGIN IMMEDIATE`` so reservation check-and-insert is serialized.
- PostgreSQL: budget rows are locked with ``SELECT ... FOR UPDATE`` before summing holds.
Callers must run ``reserve`` in its own short transaction (``Database.session()``).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mediaforge.finance.models import Budget, BudgetReservation, CostEvent, KillSwitch
from mediaforge.platform.clock import budget_period, utcnow
from mediaforge.platform.errors import (
    BudgetDenied,
    KillSwitchActive,
    NoBudgetConfigured,
    NotFound,
    ValidationFailed,
)
from mediaforge.platform.money import FxPolicy, Money

GLOBAL = "global"
BRAND = "brand"


@dataclass(frozen=True)
class SpendScope:
    owner_id: str
    brand_id: str | None = None


@dataclass(frozen=True)
class Reservation:
    group_key: str
    amount: Money
    fx_rate: Decimal
    original: Money


def _scope_filters(scope: SpendScope) -> list[tuple[str, str]]:
    keys = [(GLOBAL, "")]
    if scope.brand_id:
        keys.append((BRAND, scope.brand_id))
    return keys


def kill_switch_active(session: Session, scope: SpendScope) -> str | None:
    for scope_type, scope_id in _scope_filters(scope):
        ks = session.scalar(
            select(KillSwitch).where(
                KillSwitch.owner_id == scope.owner_id,
                KillSwitch.scope_type == scope_type,
                KillSwitch.scope_id == scope_id,
            )
        )
        if ks and ks.enabled:
            return f"{scope_type} kill switch: {ks.reason or 'no reason given'}"
    return None


def used_minor(session: Session, budget_id: str) -> int:
    held = session.scalar(
        select(func.coalesce(func.sum(BudgetReservation.amount_minor), 0)).where(
            BudgetReservation.budget_id == budget_id, BudgetReservation.status == "held"
        )
    )
    settled = session.scalar(
        select(func.coalesce(func.sum(BudgetReservation.settled_minor), 0)).where(
            BudgetReservation.budget_id == budget_id, BudgetReservation.status == "settled"
        )
    )
    return int(held or 0) + int(settled or 0)


def held_minor(session: Session, budget_id: str) -> int:
    v = session.scalar(
        select(func.coalesce(func.sum(BudgetReservation.amount_minor), 0)).where(
            BudgetReservation.budget_id == budget_id, BudgetReservation.status == "held"
        )
    )
    return int(v or 0)


def reserve(
    session: Session,
    scope: SpendScope,
    estimate: Money,
    group_key: str,
    fx: FxPolicy,
    tz: str,
) -> Reservation:
    """Hold ``estimate`` (converted to reporting currency) against every applicable budget, or raise."""
    existing = list(session.scalars(select(BudgetReservation).where(BudgetReservation.group_key == group_key)))
    amount, rate = fx.to_reporting(estimate)
    if existing:  # idempotent: a retried step re-uses its hold
        return Reservation(group_key, Money(existing[0].amount_minor, fx.reporting_currency), rate, estimate)

    reason = kill_switch_active(session, scope)
    if reason:
        raise KillSwitchActive(reason)

    period = budget_period(utcnow(), tz)
    budgets: list[Budget] = []
    for scope_type, scope_id in _scope_filters(scope):
        b = session.scalar(
            select(Budget)
            .where(
                Budget.owner_id == scope.owner_id,
                Budget.scope_type == scope_type,
                Budget.scope_id == scope_id,
                Budget.period == period,
            )
            .with_for_update()
        )
        if b is not None:
            budgets.append(b)
    if not any(b.scope_type == GLOBAL for b in budgets):
        raise NoBudgetConfigured(f"No global budget for {period}; paid calls are refused until one is set")

    for b in budgets:
        if b.currency != amount.currency:
            raise ValidationFailed(f"Budget {b.id} is in {b.currency}, spend is in {amount.currency}")
        used = used_minor(session, b.id)
        if used + amount.amount_minor > b.cap_minor:
            raise BudgetDenied(
                f"{b.scope_type} budget {period}: used {used} + requested {amount.amount_minor} "
                f"exceeds cap {b.cap_minor} ({b.currency} minor units)",
                budget_id=b.id,
                remaining_minor=max(0, b.cap_minor - used),
            )
    for b in budgets:
        session.add(
            BudgetReservation(
                owner_id=scope.owner_id, budget_id=b.id, group_key=group_key, amount_minor=amount.amount_minor
            )
        )
    session.flush()
    return Reservation(group_key, amount, rate, estimate)


def settle(
    session: Session,
    scope: SpendScope,
    group_key: str,
    actual: Money,
    fx: FxPolicy,
    tz: str,
    *,
    provider: str,
    capability: str,
    units: str | None = None,
    simulated: bool = False,
) -> CostEvent:
    """Convert held reservations into actual spend and write one cost event. Idempotent per group."""
    already = session.scalar(select(CostEvent).where(CostEvent.group_key == group_key))
    if already is not None:
        return already
    holds = list(
        session.scalars(
            select(BudgetReservation).where(
                BudgetReservation.group_key == group_key, BudgetReservation.status == "held"
            )
        )
    )
    amount, rate = fx.to_reporting(actual)
    note = None
    for r in holds:
        if amount.amount_minor > r.amount_minor:
            note = f"Actual {amount.amount_minor} exceeded estimate {r.amount_minor}; estimate bound needs review"
        r.settled_minor = amount.amount_minor
        r.status = "settled"
    ev = CostEvent(
        owner_id=scope.owner_id,
        group_key=group_key,
        brand_id=scope.brand_id,
        period=budget_period(utcnow(), tz),
        provider=provider,
        capability=capability,
        units=units,
        amount_minor=amount.amount_minor,
        currency=amount.currency,
        original_amount_minor=actual.amount_minor,
        original_currency=actual.currency,
        fx_rate=str(rate),
        simulated=simulated,
        note=note,
    )
    session.add(ev)
    session.flush()
    return ev


def release(session: Session, group_key: str) -> int:
    """Release unspent holds (failure without charge, cancellation). Returns number released."""
    holds = list(
        session.scalars(
            select(BudgetReservation).where(
                BudgetReservation.group_key == group_key, BudgetReservation.status == "held"
            )
        )
    )
    for r in holds:
        r.status = "released"
    session.flush()
    return len(holds)


# ---- configuration -------------------------------------------------------------------------------------


def set_budget(
    session: Session, owner_id: str, scope_type: str, scope_id: str | None, period: str, cap: Money
) -> Budget:
    if scope_type not in (GLOBAL, BRAND):
        raise ValidationFailed("scope_type must be global or brand")
    if scope_type == BRAND and not scope_id:
        raise ValidationFailed("brand budgets need scope_id")
    sid = scope_id or ""
    b = session.scalar(
        select(Budget).where(
            Budget.owner_id == owner_id,
            Budget.scope_type == scope_type,
            Budget.scope_id == sid,
            Budget.period == period,
        )
    )
    if b is None:
        b = Budget(owner_id=owner_id, scope_type=scope_type, scope_id=sid, period=period)
        session.add(b)
    b.cap_minor = cap.amount_minor
    b.currency = cap.currency
    session.flush()
    return b


def list_budgets(session: Session, owner_id: str, period: str | None = None) -> list[Budget]:
    q = select(Budget).where(Budget.owner_id == owner_id)
    if period:
        q = q.where(Budget.period == period)
    return list(session.scalars(q.order_by(Budget.period.desc(), Budget.scope_type)))


def set_kill_switch(
    session: Session, owner_id: str, scope_type: str, scope_id: str | None, enabled: bool, reason: str | None
) -> KillSwitch:
    if scope_type not in (GLOBAL, BRAND):
        raise ValidationFailed("scope_type must be global or brand")
    sid = scope_id or ""
    ks = session.scalar(
        select(KillSwitch).where(
            KillSwitch.owner_id == owner_id, KillSwitch.scope_type == scope_type, KillSwitch.scope_id == sid
        )
    )
    if ks is None:
        ks = KillSwitch(owner_id=owner_id, scope_type=scope_type, scope_id=sid)
        session.add(ks)
    ks.enabled = enabled
    ks.reason = reason
    session.flush()
    return ks


def usage(session: Session, owner_id: str, period: str, brand_id: str | None = None) -> dict[str, object]:
    scope_type, scope_id = (BRAND, brand_id) if brand_id else (GLOBAL, "")
    b = session.scalar(
        select(Budget).where(
            Budget.owner_id == owner_id,
            Budget.scope_type == scope_type,
            Budget.scope_id == scope_id,
            Budget.period == period,
        )
    )
    if b is None:
        raise NotFound(f"No {scope_type} budget for {period}")
    held = held_minor(session, b.id)
    used = used_minor(session, b.id)
    ev_q = select(CostEvent).where(CostEvent.owner_id == owner_id, CostEvent.period == period)
    if brand_id:
        ev_q = ev_q.where(CostEvent.brand_id == brand_id)
    by_cap: dict[tuple[str, str], int] = {}
    simulated_minor = 0
    for ev in session.scalars(ev_q):
        by_cap[(ev.capability, ev.provider)] = by_cap.get((ev.capability, ev.provider), 0) + ev.amount_minor
        if ev.simulated:
            simulated_minor += ev.amount_minor
    ks = kill_switch_active(session, SpendScope(owner_id, brand_id))
    return {
        "period": period,
        "scope_type": scope_type,
        "cap": {"amount_minor": b.cap_minor, "currency": b.currency},
        "settled": {"amount_minor": used - held, "currency": b.currency},
        "held": {"amount_minor": held, "currency": b.currency},
        "remaining": {"amount_minor": max(0, b.cap_minor - used), "currency": b.currency},
        "simulated_settled": {"amount_minor": simulated_minor, "currency": b.currency},
        "kill_switch": ks is not None,
        "by_capability": [
            {"capability": c, "provider": p, "cost": {"amount_minor": v, "currency": b.currency}}
            for (c, p), v in sorted(by_cap.items())
        ],
    }
