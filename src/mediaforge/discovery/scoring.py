"""Explainable, deterministic opportunity score (BR §3.2).

total = sum_i w_i * v_i / sum_i w_i, where v_i is the component value (0-100) when known and the
neutral value 50 when unknown. Unknown components are *stored* as null and reported through
``coverage`` (share of weight that is known); they are never presented as data.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field

NEUTRAL = 50.0
COMPONENTS = (
    "demand",
    "evergreen",
    "audience_fit",
    "competitive_gap",
    "originality",
    "visual_suitability",
    "cost_efficiency",
)


@dataclass(frozen=True)
class EvidenceInput:
    kind: str
    value: float | None
    component: str | None = None
    quality: str = "actual"


@dataclass(frozen=True)
class Score:
    components: dict[str, float | None]
    sources: dict[str, str]
    total: float
    coverage: float
    explanation: str
    weights: dict[str, float] = field(default_factory=dict)


def demand_from_pageviews(monthly_views: float) -> float:
    """Log scale: 1k views/month -> 50, 1M/month -> 100, 10/month -> ~17."""
    if monthly_views <= 0:
        return 0.0
    return round(max(0.0, min(100.0, 100.0 * math.log10(monthly_views) / 6.0)), 1)


def gap_from_competition(strong_competitors_in_top10: float) -> float:
    """Each strong competitor (top-10 result above the view threshold) removes 10 points."""
    return max(0.0, 100.0 - 10.0 * strong_competitors_in_top10)


def originality_from_similarity(max_similarity: float | None) -> float | None:
    if max_similarity is None:
        return None
    return round(100.0 * (1.0 - max(0.0, min(1.0, max_similarity))), 1)


def _clamp(v: float) -> float:
    return max(0.0, min(100.0, v))


def derive_components(
    evidence: Iterable[EvidenceInput], max_similarity: float | None
) -> tuple[dict[str, float | None], dict[str, str]]:
    """Map evidence to components. Precedence: manual > actual measurement > estimate."""
    rank = {"manual": 3, "actual": 2, "estimated": 1}
    comps: dict[str, float | None] = dict.fromkeys(COMPONENTS)
    best: dict[str, int] = {}
    sources: dict[str, str] = {}

    def put(name: str, value: float, quality: str, source: str) -> None:
        r = rank.get(quality, 0)
        if r >= best.get(name, -1):
            comps[name] = round(_clamp(value), 1)
            best[name] = r
            sources[name] = source

    for ev in evidence:
        if ev.value is None:
            continue
        if ev.kind == "wikipedia_pageviews":
            put("demand", demand_from_pageviews(ev.value), ev.quality, "wikipedia_pageviews")
        elif ev.kind == "youtube_competition":
            put("competitive_gap", gap_from_competition(ev.value), ev.quality, "youtube_competition")
        elif ev.kind in ("manual", "llm_estimate") and ev.component in COMPONENTS:
            put(ev.component, ev.value, ev.quality, ev.kind)

    orig = originality_from_similarity(max_similarity)
    if orig is not None and "originality" not in best:
        comps["originality"] = orig
        sources["originality"] = "catalog_similarity"
    return comps, sources


def score(components: dict[str, float | None], weights: dict[str, float], sources: dict[str, str]) -> Score:
    total_w = sum(weights.get(c, 0.0) for c in COMPONENTS)
    if total_w <= 0:
        raise ValueError("weights must sum to a positive number")
    known_w = 0.0
    acc = 0.0
    parts: list[str] = []
    for c in COMPONENTS:
        w = weights.get(c, 0.0)
        v = components.get(c)
        if v is None:
            acc += w * NEUTRAL
            parts.append(f"{c}=unknown (neutral {NEUTRAL:g}) x{w:g}")
        else:
            acc += w * v
            known_w += w
            parts.append(f"{c}={v:g} [{sources.get(c, '?')}] x{w:g}")
    total = round(acc / total_w, 2)
    coverage = round(known_w / total_w, 3)
    explanation = f"Weighted mean {total:g} with {coverage:.0%} of weight backed by evidence. " + "; ".join(parts)
    return Score(components, sources, total, coverage, explanation, dict(weights))
