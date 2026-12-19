from __future__ import annotations

from datetime import datetime, timedelta
from importlib import resources
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from mediaforge.catalog.models import PLATFORMS, Brand, CapabilityProfile, DestinationAccount
from mediaforge.platform.clock import utcnow
from mediaforge.platform.errors import NotFound, ValidationFailed

DEFAULT_SCORE_WEIGHTS: dict[str, float] = {
    "demand": 0.25,
    "evergreen": 0.20,
    "audience_fit": 0.15,
    "competitive_gap": 0.15,
    "originality": 0.10,
    "visual_suitability": 0.10,
    "cost_efficiency": 0.05,
}
PROFILE_STALE_AFTER = timedelta(days=90)


def validate_weights(weights: dict[str, float]) -> dict[str, float]:
    unknown = set(weights) - set(DEFAULT_SCORE_WEIGHTS)
    if unknown:
        raise ValidationFailed(f"Unknown score components: {sorted(unknown)}")
    if any(w < 0 for w in weights.values()):
        raise ValidationFailed("Weights must be non-negative")
    merged = {**DEFAULT_SCORE_WEIGHTS, **weights}
    if sum(merged.values()) <= 0:
        raise ValidationFailed("At least one weight must be positive")
    return merged


def create_brand(session: Session, owner_id: str, **fields: Any) -> Brand:
    weights = validate_weights(fields.pop("score_weights", None) or {})
    brand = Brand(owner_id=owner_id, score_weights=weights, **fields)
    session.add(brand)
    session.flush()
    return brand


def get_brand(session: Session, owner_id: str, brand_id: str) -> Brand:
    brand = session.get(Brand, brand_id)
    if brand is None or brand.owner_id != owner_id:
        raise NotFound(f"Brand {brand_id} not found")
    return brand


def list_brands(session: Session, owner_id: str, after: str | None, limit: int) -> list[Brand]:
    q = select(Brand).where(Brand.owner_id == owner_id).order_by(Brand.id).limit(limit)
    if after:
        q = q.where(Brand.id > after)
    return list(session.scalars(q))


def latest_profile(session: Session, platform: str) -> CapabilityProfile | None:
    return session.scalar(
        select(CapabilityProfile)
        .where(CapabilityProfile.platform == platform)
        .order_by(CapabilityProfile.verified_at.desc())
        .limit(1)
    )


def is_stale(profile: CapabilityProfile, now: datetime | None = None) -> bool:
    return (now or utcnow()) - profile.verified_at > PROFILE_STALE_AFTER


def create_destination_account(
    session: Session, owner_id: str, brand_id: str, platform: str, handle: str, connection_mode: str
) -> DestinationAccount:
    get_brand(session, owner_id, brand_id)
    if platform not in PLATFORMS:
        raise ValidationFailed(f"Unknown platform {platform}")
    if connection_mode != "manual":
        # API connections arrive with the connector increments (ADR-0011).
        raise ValidationFailed("Only connection_mode=manual is available in this increment")
    existing = session.scalar(
        select(DestinationAccount).where(
            DestinationAccount.owner_id == owner_id,
            DestinationAccount.platform == platform,
            DestinationAccount.handle == handle,
        )
    )
    if existing:
        raise ValidationFailed(f"{platform} account {handle} already registered")
    profile = latest_profile(session, platform)
    acct = DestinationAccount(
        owner_id=owner_id,
        brand_id=brand_id,
        platform=platform,
        handle=handle,
        connection_mode=connection_mode,
        capability_profile_id=profile.id if profile else None,
    )
    session.add(acct)
    session.flush()
    return acct


def list_destination_accounts(session: Session, owner_id: str, brand_id: str) -> list[DestinationAccount]:
    get_brand(session, owner_id, brand_id)
    return list(
        session.scalars(
            select(DestinationAccount)
            .where(DestinationAccount.owner_id == owner_id, DestinationAccount.brand_id == brand_id)
            .order_by(DestinationAccount.id)
        )
    )


def load_capability_profiles(session: Session) -> int:
    """Insert packaged profiles that are not yet present. Profiles are immutable versions."""
    text = resources.files("mediaforge.catalog").joinpath("data/capability_profiles.yaml").read_text()
    added = 0
    for item in yaml.safe_load(text):
        exists = session.scalar(
            select(CapabilityProfile).where(
                CapabilityProfile.platform == item["platform"], CapabilityProfile.version == item["version"]
            )
        )
        if exists:
            continue
        session.add(
            CapabilityProfile(
                platform=item["platform"],
                version=item["version"],
                verified_at=datetime.fromisoformat(item["verified_at"].replace("Z", "+00:00")),
                verified_by=item["verified_by"],
                doc_urls=item.get("doc_urls", []),
                spec=item.get("spec", {}),
                notes=item.get("notes"),
            )
        )
        added += 1
    session.flush()
    return added
