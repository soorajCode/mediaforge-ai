"""Idempotency keys with request hashing (ADR-0004, BR §8.1).

Same key + same request -> the stored response is replayed (``Idempotent-Replayed: true``).
Same key + different request -> 409 IDEMPOTENCY_MISMATCH. The record is written in the same transaction
as the side effect, so a crash can never leave a side effect without its record.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from mediaforge.platform.clock import utcnow
from mediaforge.platform.db import Base, IdMixin, UTCDateTime
from mediaforge.platform.errors import IdempotencyMismatch, ValidationFailed


class IdempotencyRecord(IdMixin, Base):
    __tablename__ = "idempotency_record"
    __table_args__ = (UniqueConstraint("owner_id", "key"),)
    owner_id: Mapped[str] = mapped_column(ForeignKey("owner.id"), index=True)
    key: Mapped[str] = mapped_column(String(128))
    method: Mapped[str] = mapped_column(String(8))
    path: Mapped[str] = mapped_column(String(300))
    request_sha256: Mapped[str] = mapped_column(String(64))
    status_code: Mapped[int] = mapped_column()
    response_body: Mapped[Any] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


def request_hash(method: str, path: str, body: Any) -> str:
    canonical = json.dumps({"m": method.upper(), "p": path, "b": body}, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def run_idempotent(
    session: Session,
    owner_id: str,
    key: str | None,
    method: str,
    path: str,
    body: Any,
    fn: Callable[[], tuple[int, Any]],
) -> tuple[int, Any, bool]:
    """Returns (status_code, body, replayed)."""
    if not key or not 16 <= len(key) <= 128:
        raise ValidationFailed("Idempotency-Key header is required (16-128 characters)")
    digest = request_hash(method, path, body)
    rec = session.scalar(
        select(IdempotencyRecord).where(IdempotencyRecord.owner_id == owner_id, IdempotencyRecord.key == key)
    )
    if rec is not None:
        if rec.request_sha256 != digest:
            raise IdempotencyMismatch(
                f"Idempotency-Key was first used for {rec.method} {rec.path} with a different body"
            )
        return rec.status_code, rec.response_body, True
    status, payload = fn()
    session.add(
        IdempotencyRecord(
            owner_id=owner_id,
            key=key,
            method=method.upper(),
            path=path,
            request_sha256=digest,
            status_code=status,
            response_body=payload,
        )
    )
    session.flush()
    return status, payload, False
