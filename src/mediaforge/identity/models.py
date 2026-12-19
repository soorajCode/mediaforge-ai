from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from mediaforge.platform.db import Base, CreatedMixin, IdMixin, UTCDateTime


class Owner(IdMixin, CreatedMixin, Base):
    """Tenant boundary. One owner in the pilot; every owned row carries ``owner_id``."""

    __tablename__ = "owner"
    name: Mapped[str] = mapped_column(String(200))


class ApiCredential(IdMixin, CreatedMixin, Base):
    """Stores only the SHA-256 of a bearer token. The token itself lives in the OS keychain."""

    __tablename__ = "api_credential"
    owner_id: Mapped[str] = mapped_column(ForeignKey("owner.id"), index=True)
    token_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    label: Mapped[str] = mapped_column(String(100))
    scopes: Mapped[str] = mapped_column(String(500), default="owner")
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
