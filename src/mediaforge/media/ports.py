"""Provider ports (ADR-0006). Domain code depends on these protocols, never on vendor SDKs."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from importlib import resources
from typing import Any, Protocol

import numpy as np
import yaml

from mediaforge.platform.money import Money


class ProviderError(Exception):
    """Base class for provider failures."""


class RetryableProviderError(ProviderError):
    """Timeouts, 429, 5xx. ``uncertain=True`` means the request may have been processed (e.g. timeout)."""

    def __init__(self, message: str, *, uncertain: bool = False) -> None:
        super().__init__(message)
        self.uncertain = uncertain


class PermanentProviderError(ProviderError):
    """Bad request, auth failure, unsupported: do not retry."""


@dataclass(frozen=True)
class LLMRequest:
    task: str
    system: str
    prompt: str
    max_output_tokens: int = 2000
    temperature: float = 0.7
    json_schema: dict[str, Any] | None = None
    context: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class LLMResult:
    text: str
    input_tokens: int
    output_tokens: int
    cost: Money
    provider: str
    model: str
    simulated: bool


class LLMProvider(Protocol):
    id: str
    model: str
    simulated: bool
    supports_idempotency: bool

    def estimate(self, req: LLMRequest) -> Money: ...

    def complete(self, req: LLMRequest, idempotency_key: str) -> LLMResult: ...


class Embedder(Protocol):
    id: str

    def embed(self, texts: list[str]) -> np.ndarray: ...


@dataclass(frozen=True)
class TokenPrice:
    input_per_mtok: Decimal
    output_per_mtok: Decimal
    currency: str
    source: str
    verified_at: str

    def cost(self, input_tokens: int, output_tokens: int) -> Money:
        amount = (
            Decimal(input_tokens) * self.input_per_mtok + Decimal(output_tokens) * self.output_per_mtok
        ) / Decimal(1_000_000)
        return Money.of(amount, self.currency)


def load_llm_prices() -> dict[str, TokenPrice]:
    data = yaml.safe_load(resources.files("mediaforge.media").joinpath("data/prices.yaml").read_text())
    return {
        k: TokenPrice(
            Decimal(v["input_per_mtok"]),
            Decimal(v["output_per_mtok"]),
            v["currency"],
            v["source"],
            str(v["verified_at"]),
        )
        for k, v in data["llm"].items()
    }


def conservative_input_tokens(*texts: str) -> int:
    """Upper-bound token estimate: ~3 characters per token (real tokenizers average ~4 for English)."""
    return sum(len(t) for t in texts) // 3 + 50


def embedding_to_bytes(v: np.ndarray) -> bytes:
    return np.asarray(v, dtype=np.float32).tobytes()


def embedding_from_bytes(b: bytes) -> np.ndarray:
    return np.frombuffer(b, dtype=np.float32)
