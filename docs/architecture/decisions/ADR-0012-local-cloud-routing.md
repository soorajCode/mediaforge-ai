# ADR-0012: Capability-based local/cloud routing

- **Status:** Proposed · 2026-12-19
- **Context:** See `local-vs-cloud.md`. Local video generation is impractical on M1 Pro; local images, draft TTS, alignment and embeddings are viable; cloud LLM is cheap relative to its quality advantage.
- **Decision:** The provider router selects adapters by capability and generation profile: local for IMAGE (FLUX.2 klein 4B only — never non-commercial weights), ALIGNMENT, EMBEDDING and draft TTS; licensed cloud TTS for final narration; cloud LLM for script and fact-check; cloud AI video only within per-video second caps. A single `local_gpu` concurrency slot prevents memory contention. Routing rules are data, and the Increment 2.5 benchmark spike may flip any capability to cloud.
- **Consequences:** + Saves ≈ INR 600–2,700/month on images; keeps text quality high. − Local batches take hours (run overnight).
