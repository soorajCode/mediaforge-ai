from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from sqlalchemy import select

from mediaforge.api import schemas as S
from mediaforge.api.deps import IdemDep, PrincipalDep, SessionDep, SettingsDep
from mediaforge.api.routers.catalog import ERRORS
from mediaforge.catalog.service import get_brand
from mediaforge.finance import service as fin
from mediaforge.finance.models import Budget, KillSwitch
from mediaforge.platform.money import Money

router = APIRouter(tags=["Usage"])


def _budget_out(session: Any, b: Budget) -> dict[str, Any]:
    used = fin.used_minor(session, b.id)
    return S.BudgetOut(
        id=b.id,
        scope_type=b.scope_type,
        scope_id=b.scope_id or None,
        period=b.period,
        cap=S.Money(amount_minor=b.cap_minor, currency=b.currency),
        used=S.Money(amount_minor=used, currency=b.currency),
        remaining=S.Money(amount_minor=max(0, b.cap_minor - used), currency=b.currency),
    ).model_dump(mode="json")


@router.get("/budgets", response_model=list[S.BudgetOut], operation_id="listBudgets", responses=ERRORS)
def list_budgets(
    session: SessionDep, p: PrincipalDep, period: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$")
) -> list[dict[str, Any]]:
    return [_budget_out(session, b) for b in fin.list_budgets(session, p.owner_id, period)]


@router.post("/budgets", response_model=S.BudgetOut, operation_id="setBudget", responses=ERRORS)
def set_budget(body: S.BudgetSet, idem: IdemDep, settings: SettingsDep) -> JSONResponse:
    """Create or replace the cap for a scope and month. Caps are in the reporting currency."""

    def do() -> tuple[int, Any]:
        if body.cap.currency != settings.reporting_currency:
            from mediaforge.platform.errors import ValidationFailed

            raise ValidationFailed(f"Budgets are kept in {settings.reporting_currency}")
        if body.scope_type == "brand":
            get_brand(idem.session, idem.principal.owner_id, body.scope_id or "")
        b = fin.set_budget(
            idem.session,
            idem.principal.owner_id,
            body.scope_type,
            body.scope_id,
            body.period,
            Money(body.cap.amount_minor, body.cap.currency),
        )
        return 200, _budget_out(idem.session, b)

    return idem.run(body.model_dump(mode="json"), do)


@router.get("/kill-switches", response_model=list[S.KillSwitchOut], operation_id="listKillSwitches", responses=ERRORS)
def list_kill_switches(session: SessionDep, p: PrincipalDep) -> list[dict[str, Any]]:
    rows = session.scalars(select(KillSwitch).where(KillSwitch.owner_id == p.owner_id))
    return [
        S.KillSwitchOut(
            scope_type=k.scope_type,
            scope_id=k.scope_id or None,
            enabled=k.enabled,
            reason=k.reason,
            updated_at=k.updated_at,
        ).model_dump(mode="json")
        for k in rows
    ]


@router.post("/kill-switches", response_model=S.KillSwitchOut, operation_id="setKillSwitch", responses=ERRORS)
def set_kill_switch(body: S.KillSwitchSet, idem: IdemDep) -> JSONResponse:
    """Global or per-brand kill switch: when enabled, every paid call in that scope is refused."""

    def do() -> tuple[int, Any]:
        if body.scope_type == "brand":
            get_brand(idem.session, idem.principal.owner_id, body.scope_id or "")
        k = fin.set_kill_switch(
            idem.session, idem.principal.owner_id, body.scope_type, body.scope_id, body.enabled, body.reason
        )
        return 200, S.KillSwitchOut(
            scope_type=k.scope_type,
            scope_id=k.scope_id or None,
            enabled=k.enabled,
            reason=k.reason,
            updated_at=k.updated_at,
        ).model_dump(mode="json")

    return idem.run(body.model_dump(mode="json"), do)


@router.get("/usage", response_model=S.Usage, operation_id="getUsage", responses=ERRORS)
def usage(
    session: SessionDep, p: PrincipalDep, period: str = Query(pattern=r"^\d{4}-\d{2}$"), brand_id: str | None = None
) -> dict[str, Any]:
    if brand_id:
        get_brand(session, p.owner_id, brand_id)
    return S.Usage.model_validate(fin.usage(session, p.owner_id, period, brand_id)).model_dump(mode="json")
