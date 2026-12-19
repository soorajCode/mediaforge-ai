from __future__ import annotations

import httpx

from mediaforge.jobs.context import Services
from mediaforge.media.registry import build_embedder, build_llm
from mediaforge.platform.config import Settings


def build_services(settings: Settings) -> Services:
    embedder, threshold = build_embedder(settings)
    return Services(
        settings=settings,
        llm=build_llm(settings),
        embedder=embedder,
        semantic_threshold=threshold,
        http=httpx.Client(timeout=30, follow_redirects=False),
    )
