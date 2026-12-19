# Local AI on MacBook Pro M1 Pro (32 GB) vs cloud services

**Review date:** 19 Dec 2026. Throughput figures below come from public benchmarks on **faster** Apple chips (M1 Max / M-series Pro and Max). The M1 Pro has 16 GPU cores and ~200 GB/s memory bandwidth versus 32 cores and ~400 GB/s on the M1 Max, so M1 Pro figures are **Estimates (≈1.5–2× slower)** until the Increment 2.5 benchmark spike measures them on the owner's machine.

## Summary

| Workload | Local on M1 Pro 32 GB | Cloud | Decision |
|---|---|---|---|
| **Video generation** | Impractical. Wan 2.2 14B took **82 min for a 2-second 480p clip** on an M1 Max 64 GB; LTX-2 runs but produced unusable output on Metal ([lilting.ch](https://lilting.ch/en/articles/ltx2-wan22-mac-local-video-gen)). | Veo 3.1 Lite $0.05/s (720p), Fast $0.10–0.12/s, Kling 3.0 Turbo ≈$0.11/s ([invideo pricing digest](https://invideo.io/blog/ai-video-model-pricing)) | **Cloud, capped** (≈30 s/week). Mostly replaced by stills-with-motion and diagrams. |
| **Image generation** | Viable. FLUX.2 [klein] 4B (**Apache-2.0**, [BFL](https://bfl.ai/models/flux-2-klein)) via mflux: 21 s inference / 32 s wall at 1024² on M1 Max ([lilting.ch](https://lilting.ch/en/articles/flux2-klein-4b-mflux-iris-m1-max)). **Estimate on M1 Pro: 40–65 s/image.** ~430 images/month ≈ 5–8 h of overnight batch time. | FLUX.2 klein ≈$0.015, Imagen 4 Standard $0.04, Gemini 3.1 Flash Image $0.067 per 1K image | **Local by default**, cloud fallback per scene when quality fails. Saves ≈ INR 600–2,700/month. Note: the 9B klein variant is **non-commercial** — never route to it. |
| **Narration (TTS)** | Viable for drafts. Kokoro-82M (Apache-2.0 weights, [repo](https://github.com/hexgrad/kokoro)) runs via MLX ([kokoro-mlx](https://pypi.org/project/kokoro-mlx/)); fast, but less expressive than premium voices. | ElevenLabs $0.04/1K chars (Flash) or $0.08/1K (v2/v3) ([pricing](https://elevenlabs.io/pricing/api)) ≈ USD 2.5–5/month at this volume | **Kokoro for drafts and tests; licensed cloud voice for final narration.** Voice quality is the most visible quality signal and costs < INR 550/month. |
| **Caption alignment / transcription** | Viable and cheap. Whisper-family models via `mlx-whisper` or `faster-whisper` give word timestamps for the narration we generated. | Not needed | **Local** (deterministic, free). |
| **LLM (script, fact-check)** | Possible but weak. A 35B-A3B MoE at Q4 (~20 GB) fits but leaves little RAM for images; community reports 35–55 tok/s on faster chips ([InsiderLLM](https://insiderllm.com/guides/best-local-llms-mac-2026/)). Fact-checking quality and long context are the bottleneck, not cost. | Claude Haiku 5.5 $0.10/$0.50 per MTok, Sonnet 5.5 $2/$10 ([Anthropic pricing](https://platform.claude.com/en/docs/about-claude/pricing)); Gemini 3.x Flash $0.75/$3.75 intro, $1.50/$7.50 from 1 Jan 2027 ([Google](https://cloud.google.com/vertex-ai/generative-ai/pricing)) | **Cloud**, ≈ INR 1,000/month. Local LLM is an optional adapter for bulk low-stakes tasks (topic tagging) and for a zero-spend mode. |
| **Embeddings for topic dedupe** | Trivial locally (small sentence-transformer, CPU/MPS) | Not needed | **Local** |
| **Rendering (FFmpeg)** | Fine. Apple VideoToolbox hardware H.264/HEVC encode is available; a 10-minute 1080p render with Ken Burns motion is minutes, not hours (**Estimate**, measured in spike). | Not needed until commercial scale | **Local** |
| **Diagrams (Manim)** | Fine on CPU | — | **Local** |

## Memory budget on 32 GB

The worker runs **one heavy model at a time** (enforced by a single "GPU slot" lock in the job runner). Concurrent FLUX (≈8–12 GB working set, **Estimate**) + a 20 GB LLM + macOS + browser would swap. Recommended rule: no local LLM larger than ~14B while image batches run; image and TTS batches run sequentially, ideally overnight.

## Routing policy (implemented in the provider router, ADR-0012)

```
for each media request:
  if mode == "mock": use fixture adapter
  elif capability is local-viable (image, draft TTS, alignment, embeddings) and local quality check passes: use local
  elif request is final narration: use licensed cloud TTS
  elif request is AI video: require per-video cap and remaining weekly AI-video seconds
  else: cheapest cloud adapter that satisfies the generation profile's quality tier
  always: estimate -> reserve budget -> call -> settle
```

## What the benchmark spike (Increment 2.5) must measure

| Metric | Target to keep "local" |
|---|---|
| FLUX.2 klein 4B, 1024×1024 and 1920×1088, 4 steps: wall time/image, peak RSS | ≤ 75 s/image, ≤ 14 GB |
| Kokoro: real-time factor for 7,000 chars | ≤ 0.3 (i.e. 8 min of audio in ≤ 2.5 min) |
| Whisper alignment on 8 min narration | ≤ 2 min, word-timing error ≤ 150 ms on fixture |
| FFmpeg render, 8 min 1080p30 with 70 motion stills + captions | ≤ 15 min |
| Owner blind preference: Kokoro vs licensed voice (5 clips) | Informational; owner decides |

If a target fails, the router switches that capability to cloud; no code changes outside configuration.
