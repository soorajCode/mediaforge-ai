"""Increment 1 demonstration data (acceptance criterion 1.1)."""

from __future__ import annotations

from importlib import resources
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from mediaforge.catalog import service as cat
from mediaforge.catalog.models import Brand
from mediaforge.discovery.service import DedupeConfig, create_topic

BRAND = {
    "name": "Engineering Unseen",
    "niche": "Hidden engineering behind cars, aircraft, infrastructure, machines, science and emerging technology",
    "audience": "Global English-speaking viewers curious about how things work",
    "languages": ["en"],
    "pillars": ["cars", "aircraft", "infrastructure", "machines", "emerging-tech"],
    "tone": "Calm, precise, curious; never sensational",
    "editorial_policy": "Every factual claim must be source-backed. Diagrams for mechanisms. Disclose AI use.",
}
DESTINATIONS = [
    ("youtube", "@engineeringunseen"),
    ("instagram", "engineeringunseen"),
    ("facebook", "Engineering Unseen"),
]


def seed_topics() -> list[dict[str, Any]]:
    text = resources.files("mediaforge.demo").joinpath("seed_topics.yaml").read_text()
    data: list[dict[str, Any]] = yaml.safe_load(text)
    return data


def seed(session: Session, owner_id: str, cfg: DedupeConfig, actor: str) -> Brand:
    existing = session.scalar(select(Brand).where(Brand.owner_id == owner_id, Brand.name == BRAND["name"]))
    if existing:
        return existing
    cat.load_capability_profiles(session)
    brand = cat.create_brand(session, owner_id, **BRAND)
    for platform, handle in DESTINATIONS:
        cat.create_destination_account(session, owner_id, brand.id, platform, handle, "manual")
    for t in seed_topics():
        evidence: list[dict[str, Any]] = [
            {
                "kind": "manual",
                "component": comp,
                "value": t[comp],
                "quality": "manual",
                "note": "Demo assumption (owner judgment placeholder); replace with your own",
            }
            for comp in ("audience_fit", "visual_suitability", "evergreen")
            if comp in t
        ]
        evidence += [
            {
                "kind": "wikipedia_pageviews",
                "value": None,
                "quality": "actual",
                "unit": "views/month",
                "note": "Not fetched yet: run a signal job in live mode",
            },
            {
                "kind": "youtube_competition",
                "value": None,
                "quality": "actual",
                "note": "Not fetched yet: needs a YouTube Data API key",
            },
        ]
        create_topic(
            session,
            owner_id,
            brand.id,
            title=t["title"],
            angle=t.get("angle"),
            pillar=t.get("pillar"),
            evidence=evidence,
            origin="import",
            actor=actor,
            cfg=cfg,
        )
    return brand
