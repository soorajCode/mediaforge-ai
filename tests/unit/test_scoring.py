import pytest

from mediaforge.catalog.service import DEFAULT_SCORE_WEIGHTS, validate_weights
from mediaforge.discovery.scoring import (
    NEUTRAL,
    EvidenceInput,
    demand_from_pageviews,
    derive_components,
    gap_from_competition,
    originality_from_similarity,
    score,
)
from mediaforge.platform.errors import ValidationFailed

W = DEFAULT_SCORE_WEIGHTS


def test_unknown_components_are_null_and_neutral_not_zero():
    comps, sources = derive_components([EvidenceInput("wikipedia_pageviews", None)], None)
    assert all(v is None for v in comps.values())
    s = score(comps, W, sources)
    assert s.total == NEUTRAL
    assert s.coverage == 0.0
    assert "unknown" in s.explanation


def test_null_evidence_never_becomes_zero():
    comps, _ = derive_components([EvidenceInput("youtube_competition", None)], None)
    assert comps["competitive_gap"] is None


def test_documented_formula():
    comps = {c: None for c in W}
    comps["demand"] = 100.0
    comps["evergreen"] = 0.0
    s = score(comps, W, {"demand": "x", "evergreen": "y"})
    expected = (0.25 * 100 + 0.20 * 0 + (1 - 0.45) * NEUTRAL) / 1.0
    assert s.total == pytest.approx(expected, abs=0.01)
    assert s.coverage == pytest.approx(0.45)


def test_manual_evidence_beats_estimates():
    comps, sources = derive_components(
        [
            EvidenceInput("manual", 30, "evergreen", "manual"),
            EvidenceInput("llm_estimate", 90, "evergreen", "estimated"),
        ],
        None,
    )
    assert comps["evergreen"] == 30
    assert sources["evergreen"] == "manual"


@pytest.mark.parametrize(("views", "expected"), [(1_000_000, 100.0), (1000, 50.0), (0, 0.0), (10**9, 100.0)])
def test_demand_scale(views, expected):
    assert demand_from_pageviews(views) == expected


def test_gap_and_originality():
    assert gap_from_competition(0) == 100
    assert gap_from_competition(12) == 0
    assert originality_from_similarity(0.2) == 80
    assert originality_from_similarity(None) is None


def test_weights_validation():
    assert validate_weights({"demand": 1.0})["demand"] == 1.0
    with pytest.raises(ValidationFailed):
        validate_weights({"virality": 1.0})
    with pytest.raises(ValidationFailed):
        validate_weights({"demand": -1})
    with pytest.raises(ValidationFailed):
        validate_weights(dict.fromkeys(W, 0.0))


def test_score_is_deterministic():
    comps = {
        "demand": 40.0,
        "evergreen": 70.0,
        "audience_fit": None,
        "competitive_gap": 10.0,
        "originality": 90.0,
        "visual_suitability": None,
        "cost_efficiency": 50.0,
    }
    assert score(comps, W, {}).total == score(dict(comps), dict(W), {}).total
