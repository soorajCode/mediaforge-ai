from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy import select

from mediaforge.api import schemas as S
from mediaforge.api import views
from mediaforge.api.deps import IdemDep, PrincipalDep, SessionDep
from mediaforge.catalog import service as cat
from mediaforge.catalog.models import CapabilityProfile

router = APIRouter(tags=["Brands"])
# Explicit descriptions: FastAPI otherwise uses Python's HTTPStatus phrases, which differ between
# Python versions (422 is "Unprocessable Entity" in 3.12, "Unprocessable Content" in 3.13).
_DESCRIPTIONS = {
    400: "Malformed request",
    401: "Missing or invalid owner token",
    404: "Not found (or owned by someone else)",
    409: "Conflict: invalid transition, stale version or idempotency key reuse",
    422: "Validation failed",
}
ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": S.Problem, "description": text, "content": {"application/problem+json": {}}}
    for code, text in _DESCRIPTIONS.items()
}


@router.get("/brands", response_model=S.BrandPage, operation_id="listBrands", responses=ERRORS)
def list_brands(
    session: SessionDep, p: PrincipalDep, cursor: str | None = None, limit: Annotated[int, Query(ge=1, le=100)] = 25
) -> dict[str, Any]:
    items = cat.list_brands(session, p.owner_id, cursor, limit + 1)
    nxt = items[limit - 1].id if len(items) > limit else None
    return {"items": [views.brand(b) for b in items[:limit]], "page": {"next_cursor": nxt}}


@router.post(
    "/brands", status_code=status.HTTP_201_CREATED, response_model=S.Brand, operation_id="createBrand", responses=ERRORS
)
def create_brand(body: S.BrandCreate, idem: IdemDep) -> JSONResponse:
    def do() -> tuple[int, Any]:
        data = body.model_dump()
        weights = {k: v for k, v in (data.pop("score_weights") or {}).items() if v is not None}
        b = cat.create_brand(idem.session, idem.principal.owner_id, score_weights=weights, **data)
        return 201, views.brand(b)

    return idem.run(body.model_dump(mode="json"), do)


@router.get("/brands/{brand_id}", response_model=S.Brand, operation_id="getBrand", responses=ERRORS)
def get_brand(brand_id: str, session: SessionDep, p: PrincipalDep) -> dict[str, Any]:
    return views.brand(cat.get_brand(session, p.owner_id, brand_id))


@router.get(
    "/brands/{brand_id}/destination-accounts",
    response_model=list[S.DestinationAccount],
    operation_id="listDestinationAccounts",
    responses=ERRORS,
)
def list_accounts(brand_id: str, session: SessionDep, p: PrincipalDep) -> list[dict[str, Any]]:
    return [views.account(session, a) for a in cat.list_destination_accounts(session, p.owner_id, brand_id)]


@router.post(
    "/brands/{brand_id}/destination-accounts",
    status_code=201,
    response_model=S.DestinationAccount,
    operation_id="createDestinationAccount",
    responses=ERRORS,
)
def create_account(brand_id: str, body: S.DestinationAccountCreate, idem: IdemDep) -> JSONResponse:
    def do() -> tuple[int, Any]:
        a = cat.create_destination_account(
            idem.session, idem.principal.owner_id, brand_id, body.platform, body.handle, body.connection_mode
        )
        return 201, views.account(idem.session, a)

    return idem.run(body.model_dump(mode="json"), do)


@router.get(
    "/capability-profiles",
    response_model=list[S.CapabilityProfile],
    operation_id="listCapabilityProfiles",
    responses=ERRORS,
)
def list_profiles(session: SessionDep, _p: PrincipalDep) -> list[dict[str, Any]]:
    rows = session.scalars(
        select(CapabilityProfile).order_by(CapabilityProfile.platform, CapabilityProfile.verified_at.desc())
    )
    return [views.profile(r) for r in rows]
