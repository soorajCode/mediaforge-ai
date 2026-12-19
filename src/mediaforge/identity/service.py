"""Authentication behind an interface so OIDC / scoped API keys can replace it at Stage 2 (ADR-0013)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from mediaforge.identity.models import ApiCredential, Owner
from mediaforge.platform.errors import Unauthorized


@dataclass(frozen=True)
class Principal:
    owner_id: str
    credential_id: str
    scopes: frozenset[str]

    @property
    def actor(self) -> str:
        return f"owner:{self.owner_id}"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_owner(session: Session, name: str) -> Owner:
    owner = Owner(name=name)
    session.add(owner)
    session.flush()
    return owner


def issue_token(session: Session, owner_id: str, label: str = "owner") -> str:
    token = "mf_" + secrets.token_urlsafe(32)
    session.add(ApiCredential(owner_id=owner_id, token_sha256=hash_token(token), label=label))
    session.flush()
    return token


def authenticate(session: Session, token: str | None) -> Principal:
    if not token:
        raise Unauthorized("Missing bearer token")
    digest = hash_token(token)
    cred = session.scalar(select(ApiCredential).where(ApiCredential.token_sha256 == digest))
    if cred is None or cred.revoked_at is not None or not hmac.compare_digest(cred.token_sha256, digest):
        raise Unauthorized("Invalid or revoked token")
    return Principal(cred.owner_id, cred.id, frozenset(cred.scopes.split(",")))
