"""Built-in job kinds for Increment 1."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from mediaforge.catalog.service import get_brand
from mediaforge.discovery import angles as angles_fn
from mediaforge.discovery import signals
from mediaforge.discovery.models import Evidence, Topic
from mediaforge.discovery.service import DedupeConfig, create_topic, get_topic, rescore_topic
from mediaforge.finance.service import SpendScope
from mediaforge.jobs.context import StepContext
from mediaforge.jobs.registry import JobDef, StepDef, register
from mediaforge.platform.clock import utcnow
from mediaforge.platform.secrets import get_secret


def _dedupe(ctx: StepContext) -> DedupeConfig:
    return DedupeConfig(ctx.services.embedder, ctx.services.semantic_threshold, ctx.settings.near_exact_threshold)


# ---- propose_angles ----------------------------------------------------------------------------------------


def _generate_angles(ctx: StepContext) -> dict[str, Any]:
    brand_id = ctx.payload["brand_id"]
    count = int(ctx.payload.get("count", 5))
    with ctx.db.session() as s:
        brand = get_brand(s, ctx.owner_id, brand_id)
        existing = [t.title for t in s.scalars(select(Topic).where(Topic.brand_id == brand_id))]
        req = angles_fn.build_request(
            brand.niche, brand.audience, list(brand.pillars), existing, count, seed=ctx.job_id
        )
    result = ctx.paid_llm_call(req, SpendScope(ctx.owner_id, brand_id))
    parsed = angles_fn.parse_response(result.text)
    return {
        "angles": [a.model_dump() for a in parsed.angles],
        "prompt_version": angles_fn.PROMPT_VERSION,
        "provider": result.provider,
        "model": result.model,
        "simulated": result.simulated,
    }


def _create_angle_topics(ctx: StepContext) -> dict[str, Any]:
    angles = ctx.previous["generate"]["angles"]
    simulated = bool(ctx.previous["generate"].get("simulated"))
    brand_id = ctx.payload["brand_id"]
    cfg = _dedupe(ctx)
    with ctx.db.session() as s:
        # Idempotent: the checkpoint and the topics are written in the same transaction.
        step = ctx.load_step(s)
        if "created" in (step.checkpoint or {}):
            return {"topic_ids": step.checkpoint["created"]}
        ids: list[str] = []
        for a in angles:
            evidence = [
                {
                    "kind": "llm_estimate",
                    "component": comp,
                    "value": a.get(comp),
                    "quality": "estimated",
                    "note": f"{'Simulated ' if simulated else ''}LLM self-assessment ({angles_fn.PROMPT_VERSION})",
                }
                for comp in ("evergreen", "visual_suitability")
                if a.get(comp) is not None
            ]
            t = create_topic(
                s,
                ctx.owner_id,
                brand_id,
                title=a["title"],
                angle=a.get("angle"),
                pillar=a.get("pillar"),
                evidence=evidence,
                origin="llm_angles",
                actor=ctx.actor,
                cfg=cfg,
                correlation_id=ctx.correlation_id,
            )
            ids.append(t.id)
        ctx.write_checkpoint(s, created=ids)
    return {"topic_ids": ids}


PROPOSE_ANGLES = register(
    JobDef(
        kind="propose_angles",
        subject_type="brand",
        steps=(
            StepDef("generate", _generate_angles, "non_idempotent_remote", max_attempts=3),
            StepDef("create_topics", _create_angle_topics, "pure", max_attempts=3),
        ),
    )
)


# ---- refresh_signals ---------------------------------------------------------------------------------------


def _store_signal(ctx: StepContext, sig: signals.Signal) -> dict[str, Any]:
    with ctx.db.session() as s:
        step = ctx.load_step(s)
        if "evidence_id" in (step.checkpoint or {}):
            return {"evidence_id": step.checkpoint["evidence_id"]}
        topic = get_topic(s, ctx.owner_id, ctx.payload["topic_id"])
        ev = Evidence(
            owner_id=ctx.owner_id,
            topic_id=topic.id,
            kind=sig.kind,
            value=sig.value,
            unit=sig.unit,
            window=sig.window,
            source_url=sig.source_url,
            quality=sig.quality,
            note=sig.note,
        )
        s.add(ev)
        s.flush()
        ctx.write_checkpoint(s, evidence_id=ev.id)
        return {"evidence_id": ev.id, "value": sig.value, "note": sig.note}


def _wikipedia(ctx: StepContext) -> dict[str, Any]:
    with ctx.db.session() as s:
        title = get_topic(s, ctx.owner_id, ctx.payload["topic_id"]).title
    if ctx.settings.mode == "mock":
        sig = signals.Signal(
            "wikipedia_pageviews",
            None,
            "views/month",
            None,
            None,
            "actual",
            "Mock mode: external signals not fetched; value unknown",
        )
    else:
        sig = signals.wikipedia_pageviews(ctx.services.http, title, utcnow(), ctx.payload.get("wikipedia_article"))
    return _store_signal(ctx, sig)


def _youtube(ctx: StepContext) -> dict[str, Any]:
    with ctx.db.session() as s:
        title = get_topic(s, ctx.owner_id, ctx.payload["topic_id"]).title
    key = None if ctx.settings.mode == "mock" else get_secret(ctx.settings.youtube_api_key_ref)
    sig = signals.youtube_competition(ctx.services.http, title, key)
    return _store_signal(ctx, sig)


def _rescore(ctx: StepContext) -> dict[str, Any]:
    with ctx.db.session() as s:
        topic = get_topic(s, ctx.owner_id, ctx.payload["topic_id"])
        card = rescore_topic(s, ctx.owner_id, topic, _dedupe(ctx))
        return {"score_card_id": card.id, "total": card.total, "coverage": card.coverage}


REFRESH_SIGNALS = register(
    JobDef(
        kind="refresh_signals",
        subject_type="topic",
        steps=(
            StepDef("wikipedia_pageviews", _wikipedia, "idempotent_remote"),
            StepDef("youtube_competition", _youtube, "idempotent_remote"),
            StepDef("rescore", _rescore, "pure"),
        ),
    )
)
