"""LLM adapters: deterministic mock, Anthropic Messages API, and any OpenAI-compatible endpoint
(OpenAI, Google's OpenAI-compatible Gemini endpoint, LM Studio, Ollama, MLX servers...).

Plain ``httpx`` keeps dependencies small and makes recorded-HTTP tests straightforward.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import random
import time
from pathlib import Path
from typing import Any

import httpx

from mediaforge.media.ports import (
    LLMRequest,
    LLMResult,
    PermanentProviderError,
    RetryableProviderError,
    TokenPrice,
    conservative_input_tokens,
)
from mediaforge.platform.money import Money

_ANGLE_SUBJECTS = [
    ("turbocharger", "How exhaust energy is recycled to force more air into an engine"),
    ("disc brakes", "Where a car's kinetic energy goes when you stop"),
    ("jet engine bypass", "Why most of a modern jet engine's thrust skips the combustion chamber"),
    ("suspension bridge cables", "How thousands of thin wires carry a whole roadway"),
    ("CVT gearbox", "A gearbox with no gears: how continuously variable transmissions work"),
    ("aircraft flaps", "Why wings change shape before landing"),
    ("power grid frequency", "Why the grid must stay at exactly 50 Hz"),
    ("elevator safety brakes", "What actually stops a falling elevator"),
    ("tunnel boring machines", "How a 1,000-tonne machine digs and builds a tunnel at once"),
    ("lithium-ion battery cells", "What happens inside a battery as it charges"),
    ("hydraulic excavators", "How a small pump moves a 20-tonne arm"),
    ("dam spillways", "How dams release floods without destroying themselves"),
    ("railway switches", "How a train changes tracks at speed"),
    ("heat pumps", "Moving heat uphill: why heat pumps beat heaters"),
    ("differential gears", "Why a car's wheels must turn at different speeds"),
]


def _hash_int(*parts: str) -> int:
    return int.from_bytes(hashlib.sha256("|".join(parts).encode()).digest()[:8], "big")


class MockLLM:
    """Deterministic, offline, free. Honours idempotency keys like a real provider and records each
    *charged* call in a JSON-lines ledger (used by crash tests to prove no duplicate charges)."""

    supports_idempotency = True
    simulated = True

    def __init__(self, price: TokenPrice, ledger_path: Path | None = None, delay_s: float = 0.0) -> None:
        self.id = "mock"
        self.model = "mock-llm-1"
        self.price = price
        self.ledger_path = ledger_path
        self.delay_s = delay_s

    def estimate(self, req: LLMRequest) -> Money:
        return self.price.cost(conservative_input_tokens(req.system, req.prompt), req.max_output_tokens)

    def _respond(self, req: LLMRequest) -> str:
        if req.task == "propose_angles":
            count = int(req.context.get("count", 5))
            seed = str(req.context.get("seed", ""))
            rng = random.Random(_hash_int(seed, req.prompt))  # noqa: S311 - deterministic fixture data
            picks = rng.sample(_ANGLE_SUBJECTS, k=min(count, len(_ANGLE_SUBJECTS)))
            angles = [
                {
                    "title": f"How {subject} {'work' if subject.endswith('s') else 'works'}",
                    "angle": angle,
                    "pillar": "machines",
                    "evergreen": 60 + rng.randint(0, 35),
                    "visual_suitability": 55 + rng.randint(0, 40),
                    "rationale": "Simulated angle from the mock provider.",
                }
                for subject, angle in picks
            ]
            return json.dumps({"angles": angles})
        return json.dumps({"echo": req.prompt[:200]})

    def complete(self, req: LLMRequest, idempotency_key: str) -> LLMResult:
        if self.delay_s:
            time.sleep(self.delay_s)
        text = self._respond(req)
        in_tok = conservative_input_tokens(req.system, req.prompt) - 50
        out_tok = max(1, len(text) // 4)
        self._charge(idempotency_key, in_tok, out_tok)
        return LLMResult(text, in_tok, out_tok, self.price.cost(in_tok, out_tok), self.id, self.model, True)

    def _charge(self, key: str, in_tok: int, out_tok: int) -> None:
        if not self.ledger_path:
            return
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.ledger_path, "a+", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            seen = {json.loads(line)["key"] for line in f if line.strip()}
            if key not in seen:  # provider-side idempotency: same key is not charged twice
                f.write(json.dumps({"key": key, "in": in_tok, "out": out_tok, "at": time.time()}) + "\n")
            fcntl.flock(f, fcntl.LOCK_UN)


def charged_keys(ledger_path: Path) -> list[str]:
    if not ledger_path.exists():
        return []
    return [json.loads(line)["key"] for line in ledger_path.read_text().splitlines() if line.strip()]


def _raise_for(resp: httpx.Response) -> None:
    if resp.status_code == 429 or resp.status_code >= 500:
        raise RetryableProviderError(f"HTTP {resp.status_code}")
    if resp.status_code >= 400:
        raise PermanentProviderError(f"HTTP {resp.status_code}: {resp.text[:300]}")


class AnthropicLLM:
    supports_idempotency = False  # no request idempotency key on the Messages API
    simulated = False

    def __init__(
        self,
        api_key: str,
        model: str,
        price: TokenPrice,
        base_url: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.id = "anthropic"
        self.model = model
        self.price = price
        self._key = api_key
        self._base = base_url or "https://api.anthropic.com"
        self._client = client or httpx.Client(timeout=120)

    def estimate(self, req: LLMRequest) -> Money:
        return self.price.cost(conservative_input_tokens(req.system, req.prompt), req.max_output_tokens)

    def complete(self, req: LLMRequest, idempotency_key: str) -> LLMResult:
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": req.max_output_tokens,
            "temperature": req.temperature,
            "system": req.system,
            "messages": [{"role": "user", "content": req.prompt}],
        }
        try:
            resp = self._client.post(
                f"{self._base}/v1/messages",
                json=body,
                headers={"x-api-key": self._key, "anthropic-version": "2023-06-01"},
            )
        except httpx.TimeoutException as e:
            raise RetryableProviderError("timeout", uncertain=True) from e
        _raise_for(resp)
        data = resp.json()
        text = "".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text")
        usage = data.get("usage", {})
        in_tok, out_tok = int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))
        return LLMResult(text, in_tok, out_tok, self.price.cost(in_tok, out_tok), self.id, self.model, False)


class OpenAICompatibleLLM:
    supports_idempotency = False
    simulated = False

    def __init__(
        self,
        base_url: str,
        model: str,
        price: TokenPrice,
        api_key: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.id = "openai_compatible"
        self.model = model
        self.price = price
        self._key = api_key
        self._base = base_url.rstrip("/")
        self._client = client or httpx.Client(timeout=300)

    def estimate(self, req: LLMRequest) -> Money:
        return self.price.cost(conservative_input_tokens(req.system, req.prompt), req.max_output_tokens)

    def complete(self, req: LLMRequest, idempotency_key: str) -> LLMResult:
        headers = {"Authorization": f"Bearer {self._key}"} if self._key else {}
        body = {
            "model": self.model,
            "max_tokens": req.max_output_tokens,
            "temperature": req.temperature,
            "messages": [{"role": "system", "content": req.system}, {"role": "user", "content": req.prompt}],
        }
        try:
            resp = self._client.post(f"{self._base}/chat/completions", json=body, headers=headers)
        except httpx.TimeoutException as e:
            raise RetryableProviderError("timeout", uncertain=True) from e
        _raise_for(resp)
        data = resp.json()
        text = data["choices"][0]["message"]["content"] or ""
        usage = data.get("usage", {})
        in_tok, out_tok = int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))
        return LLMResult(text, in_tok, out_tok, self.price.cost(in_tok, out_tok), self.id, self.model, False)
