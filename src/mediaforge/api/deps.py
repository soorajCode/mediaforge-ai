from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Header, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from mediaforge.api.idempotency import run_idempotent
from mediaforge.discovery.service import DedupeConfig
from mediaforge.identity.service import Principal, authenticate
from mediaforge.jobs.context import Services
from mediaforge.platform.config import Settings
from mediaforge.platform.db import Database

bearer = HTTPBearer(
    auto_error=False, scheme_name="ownerToken", description="Owner token (loopback pilot). See ADR-0013."
)


def get_db(request: Request) -> Database:
    db: Database = request.app.state.db
    return db


def get_settings_dep(request: Request) -> Settings:
    s: Settings = request.app.state.settings
    return s


def get_services(request: Request) -> Services:
    svc: Services = request.app.state.services
    return svc


def get_session(db: Annotated[Database, Depends(get_db)]) -> Iterator[Session]:
    with db.session() as s:
        yield s


def get_principal(
    session: Annotated[Session, Depends(get_session)],
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal:
    return authenticate(session, creds.credentials if creds else None)


def get_dedupe(services: Annotated[Services, Depends(get_services)]) -> DedupeConfig:
    return DedupeConfig(services.embedder, services.semantic_threshold, services.settings.near_exact_threshold)


SessionDep = Annotated[Session, Depends(get_session)]
PrincipalDep = Annotated[Principal, Depends(get_principal)]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
ServicesDep = Annotated[Services, Depends(get_services)]
DedupeDep = Annotated[DedupeConfig, Depends(get_dedupe)]
IdemKey = Annotated[
    str | None,
    Header(
        alias="Idempotency-Key",
        min_length=16,
        max_length=128,
        description="Required on every POST that creates, changes or spends.",
    ),
]


@dataclass
class Idem:
    session: Session
    principal: Principal
    key: str | None
    request: Request

    def run(self, body: Any, fn: Any, location: str | None = None) -> JSONResponse:
        status, payload, replayed = run_idempotent(
            self.session,
            self.principal.owner_id,
            self.key,
            self.request.method,
            self.request.url.path,
            body,
            fn,
        )
        headers = {"Idempotent-Replayed": "true" if replayed else "false"}
        if location is None and isinstance(payload, dict) and payload.get("status_url"):
            location = str(payload["status_url"])
        if location:
            headers["Location"] = location
        return JSONResponse(status_code=status, content=payload, headers=headers)


def get_idem(request: Request, session: SessionDep, principal: PrincipalDep, key: IdemKey = None) -> Idem:
    return Idem(session, principal, key, request)


IdemDep = Annotated[Idem, Depends(get_idem)]
