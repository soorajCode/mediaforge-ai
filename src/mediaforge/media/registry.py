"""Chooses provider adapters from configuration (ADR-0006/0012). The only importer of adapters."""

from __future__ import annotations

from mediaforge.media.adapters.embeddings import FastEmbedEmbedder, LexicalEmbedder
from mediaforge.media.adapters.llm import AnthropicLLM, MockLLM, OpenAICompatibleLLM
from mediaforge.media.ports import Embedder, LLMProvider, load_llm_prices
from mediaforge.platform.config import Settings
from mediaforge.platform.errors import CapabilityUnsupported
from mediaforge.platform.secrets import get_secret


def build_llm(settings: Settings) -> LLMProvider:
    prices = load_llm_prices()
    provider = "mock" if settings.mode == "mock" else settings.llm_provider
    if provider == "mock":
        return MockLLM(prices["mock"], settings.mock_ledger_path, settings.mock_llm_delay_s)
    if provider == "anthropic":
        model = settings.llm_model or "claude-haiku-5-5"
        key = get_secret("anthropic_api_key")
        if not key:
            raise CapabilityUnsupported("anthropic_api_key not found in keychain/env")
        return AnthropicLLM(key, model, prices[f"anthropic/{model}"], settings.llm_base_url)
    if provider == "openai_compatible":
        if not settings.llm_base_url or not settings.llm_model:
            raise CapabilityUnsupported("openai_compatible needs MEDIAFORGE_LLM_BASE_URL and MEDIAFORGE_LLM_MODEL")
        price = prices.get(f"openai_compatible/{settings.llm_model}", prices["openai_compatible/local"])
        return OpenAICompatibleLLM(
            settings.llm_base_url, settings.llm_model, price, get_secret("openai_compatible_api_key")
        )
    raise CapabilityUnsupported(f"Unknown LLM provider {provider}")


def build_embedder(settings: Settings) -> tuple[Embedder, float]:
    """Returns the embedder and its semantic-duplicate threshold."""
    if settings.embedding_provider == "fastembed":
        emb: FastEmbedEmbedder | LexicalEmbedder = FastEmbedEmbedder(settings.embedding_model)
    elif settings.embedding_provider == "lexical":
        emb = LexicalEmbedder()
    else:
        raise CapabilityUnsupported(f"Unknown embedding provider {settings.embedding_provider}")
    threshold = settings.semantic_duplicate_threshold or emb.default_threshold
    return emb, threshold
