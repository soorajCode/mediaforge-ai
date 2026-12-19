"""Provider adapters against recorded HTTP responses (no network)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest
import respx

from mediaforge.discovery import signals
from mediaforge.discovery.angles import build_request, parse_response
from mediaforge.media.adapters.llm import AnthropicLLM, MockLLM, OpenAICompatibleLLM, charged_keys
from mediaforge.media.ports import LLMRequest, PermanentProviderError, RetryableProviderError, TokenPrice

PRICE = TokenPrice(Decimal("2"), Decimal("10"), "USD", "test", "2026-12-19")
REQ = LLMRequest(task="x", system="sys", prompt="hello", max_output_tokens=100)


def test_estimate_is_an_upper_bound():
    llm = AnthropicLLM("k", "m", PRICE, client=httpx.Client())
    est = llm.estimate(REQ)
    # actual usage for this tiny prompt is far below the conservative estimate
    assert est.amount_minor >= PRICE.cost(10, 100).amount_minor


@respx.mock
def test_anthropic_success_and_usage_based_cost():
    respx.post("https://api.anthropic.com/v1/messages").mock(
        return_value=httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": '{"ok":1}'}],
                "usage": {"input_tokens": 1000, "output_tokens": 500},
            },
        )
    )
    r = AnthropicLLM("k", "m", PRICE, client=httpx.Client()).complete(REQ, "idem")
    assert r.text == '{"ok":1}'
    assert r.input_tokens == 1000
    assert r.cost.amount_minor == 1  # $0.002 + $0.005 = $0.007 -> rounds up to 1 cent
    assert respx.calls.last.request.headers["x-api-key"] == "k"


@respx.mock
@pytest.mark.parametrize(
    ("status", "exc"),
    [
        (429, RetryableProviderError),
        (503, RetryableProviderError),
        (400, PermanentProviderError),
        (401, PermanentProviderError),
    ],
)
def test_http_errors_are_classified(status, exc):
    respx.post("http://local:1234/v1/chat/completions").mock(return_value=httpx.Response(status, text="err"))
    with pytest.raises(exc):
        OpenAICompatibleLLM("http://local:1234/v1", "m", PRICE, client=httpx.Client()).complete(REQ, "k")


@respx.mock
def test_timeout_is_retryable_but_uncertain():
    respx.post("https://api.anthropic.com/v1/messages").mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(RetryableProviderError) as e:
        AnthropicLLM("k", "m", PRICE, client=httpx.Client()).complete(REQ, "idem")
    assert e.value.uncertain is True


def test_mock_llm_is_deterministic_and_idempotent(tmp_path):
    led = tmp_path / "l.jsonl"
    m = MockLLM(PRICE, led)
    req = build_request("engineering", "all", [], [], 4, seed="job-1")
    a = m.complete(req, "k1")
    b = m.complete(req, "k1")
    assert a.text == b.text
    assert a.simulated
    assert charged_keys(led) == ["k1"]
    assert len(parse_response(a.text).angles) == 4


def test_parse_response_rejects_garbage():
    with pytest.raises(PermanentProviderError):
        parse_response("no json here")
    with pytest.raises(PermanentProviderError):
        parse_response('{"angles": [{"title": "x"}]}')


@respx.mock
def test_wikipedia_pageviews_average():
    respx.get(signals.WIKI_SEARCH).mock(return_value=httpx.Response(200, json=["q", ["Turbocharger"], [""], [""]]))
    respx.get(url__startswith=signals.PAGEVIEWS + "/Turbocharger/monthly/").mock(
        return_value=httpx.Response(200, json={"items": [{"views": 30000}, {"views": 50000}]})
    )
    s = signals.wikipedia_pageviews(httpx.Client(), "How a turbocharger works", datetime(2026, 12, 19, tzinfo=UTC))
    assert s.value == 40000
    assert s.quality == "actual"
    assert "Turbocharger" in s.source_url


@respx.mock
def test_wikipedia_no_article_is_unknown_not_zero():
    respx.get(signals.WIKI_SEARCH).mock(return_value=httpx.Response(200, json=["q", [], [], []]))
    s = signals.wikipedia_pageviews(httpx.Client(), "xyzzy", datetime(2026, 12, 19, tzinfo=UTC))
    assert s.value is None
    assert "No matching" in s.note


def test_youtube_without_key_is_unknown():
    s = signals.youtube_competition(httpx.Client(), "t", None)
    assert s.value is None
    assert "not configured" in s.note


@respx.mock
def test_youtube_competition_counts_strong_results():
    respx.get(signals.YT_SEARCH).mock(
        return_value=httpx.Response(
            200, json={"items": [{"id": {"videoId": "a"}}, {"id": {"videoId": "b"}}, {"id": {"videoId": "c"}}]}
        )
    )
    respx.get(signals.YT_VIDEOS).mock(
        return_value=httpx.Response(
            200,
            json={
                "items": [
                    {"statistics": {"viewCount": "2500000"}},
                    {"statistics": {"viewCount": "900"}},
                    {"statistics": {"viewCount": "150000"}},
                ]
            },
        )
    )
    s = signals.youtube_competition(httpx.Client(), "turbo", "KEY")
    assert s.value == 2.0
