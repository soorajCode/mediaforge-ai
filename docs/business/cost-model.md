# MediaForge AI — Pilot cost model

**Date:** 19 Dec 2026 · **Status:** Proposed. Prices were checked on this date from the sources linked; re-verify before spending. Nothing here has been purchased or signed up for.

## 1. Assumptions

| # | Assumption | Value | Basis |
|---|---|---|---|
| A1 | Exchange rate | 1 USD = INR 92.1 | [InvestingCube, 17 Dec 2026](https://www.investingcube.com/cryptocurrency/usd-inr-forecast-rupee-pulls-back-from-96-78-peak-to-92-15/) |
| A2 | Tax + card FX overhead on foreign USD services | +20% | **Assumption** (GST on imported digital services + forex markup); accountant to confirm |
| A3 | Weeks per month | 4.33 | |
| A4 | Weekly output | 1 master (8 min, 480 s) + 3 shorts (~50 s each) | BR §1 |
| A5 | Narration length | ~150 words/min ⇒ master ≈ 7,200 chars, shorts ≈ 2,250 chars ⇒ 9,450 chars/week | **Estimate** |
| A6 | Retake factor (narration, images, AI video) | 1.5× narration and video, 2× images | **Estimate** |
| A7 | New AI stills per week | 50 (master ~40 after diagrams/footage take ~40% of ~70 scene slots; shorts ~10 vertical) | **Estimate**, ADR-0007 |
| A8 | AI video seconds per week | 30 s new generation (shorts reuse master clips) | ADR-0007 cap |
| A9 | LLM tokens per weekly package | ~400K input (sources) + ~60K output on a mid-tier model; small model for copy/angles; ~50 web searches | **Estimate** |
| A10 | Music and stock footage | INR 0, using libraries whose licence covers all target platforms, verified per asset | **Assumption** — must be checked per track/clip |
| A11 | Hardware, electricity, internet, owner time | Excluded | Existing |

## 2. Unit prices used

| Service | Price | Source |
|---|---|---|
| ElevenLabs TTS v2/v3 | $0.08 / 1K chars (Flash $0.04) | [elevenlabs.io/pricing/api](https://elevenlabs.io/pricing/api) |
| Veo 3.1 Lite | $0.05/s 720p, $0.08/s 1080p (audio included) | [invideo digest of Google pricing](https://invideo.io/blog/ai-video-model-pricing) |
| Veo 3.1 Fast | $0.10/s 720p, $0.12/s 1080p | same |
| Kling 3.0 Turbo | ≈$0.11/s 720p | same |
| FLUX.2 klein (API) | ≈$0.015/image | [invideo image digest](https://invideo.io/blog/ai-image-model-pricing/) |
| Imagen 4 Standard | $0.04/image | same |
| Gemini 3.1 Flash Image | $0.067 per 1K image | [Google Cloud pricing](https://cloud.google.com/vertex-ai/generative-ai/pricing) |
| Claude Sonnet 5.5 | $2 in / $10 out per MTok (batch −50%) | [Anthropic pricing](https://platform.claude.com/en/docs/about-claude/pricing) |
| Claude Haiku 5.5 | $0.10 in / $0.50 out per MTok (≤100K prompt) | same |
| Gemini 3.x Flash | $0.75 / $3.75 per MTok until 31 Dec 2026, then $1.50 / $7.50 | [Google Cloud pricing](https://cloud.google.com/vertex-ai/generative-ai/pricing) |
| Web search tool calls | ≈$10 / 1,000 searches | **Assumption** — verify for the chosen provider |
| Local FLUX.2 klein 4B, Kokoro, Whisper, Manim, FFmpeg | $0 | Open licences (Apache-2.0/MIT) |

## 3. Monthly cost by line (recommended configuration)

| Line | Calculation | USD/month (list) |
|---|---|---|
| Final narration (ElevenLabs v3) | 9,450 × 1.5 × 4.33 = 61.4K chars × $0.08/1K | 4.91 |
| Images | 433 local generations | 0.00 |
| AI video hero shots (Veo 3.1 Lite) | 30 s × 1.5 × 4.33 = 195 s × $0.05 (720p) … $0.08 (1080p) | 9.74 – 15.59 |
| LLM (script, fact-check, storyboard, copy) | 4.33 × ($0.80 in + $0.60 out + $0.05 small model + $0.50 search) + $0.50 discovery | ≈ 9.00 |
| Off-site backup (optional, ~100 GB object storage) | **Assumption** ≈ $0.015/GB-month | 1.50 |
| Music, stock footage | A10 | 0.00 |
| **Subtotal (list price)** | | **25.15 – 31.00** |
| + 20% tax/FX overhead (A2) | | **30.18 – 37.20** |
| **INR/month** | × 92.1 | **≈ INR 2,780 – 3,430** |
| Headroom vs INR 5,000 cap | | **INR 1,570 – 2,220 (31–44%)** |

Per weekly package (1 master + 3 shorts, ≈10.5 finished minutes): **≈ INR 640–790**, i.e. **≈ INR 61–75 per finished minute**.

Narration choice per video changes this line only: licensed cloud voice ≈ USD 4.91/month (as above), local voice USD 0, owner's own recording USD 0 (owner time instead). The design is provider-agnostic; vendor prices here are costing examples.

## 4. Scenarios

| Scenario | What changes | INR/month (incl. overhead) | Within cap? |
|---|---|---|---|
| **S0 Mock-only** | All providers mocked; renders marked `is_simulated` | **0** | Yes |
| **S1 Zero-cash local** | Kokoro for final narration, local FLUX, local LLM, no AI video | **0** cash; lower narration and fact-check quality | Yes |
| **S2 Recommended lean** | Section 3 with 720p AI video | **≈ 2,780** | Yes |
| **S3 Recommended standard** | Section 3 with 1080p AI video | **≈ 3,430** | Yes |
| S4 S3 + cloud images | FLUX.2 klein API ($6.50) … Gemini Flash Image ($29) instead of local | ≈ 4,150 – 6,640 | Only with the cheapest image API |
| S5 Fully AI-generated video, Veo 3.1 Lite 720p | 630 s/week × 1.5 × 4.33 = 4,092 s × $0.05 | ≈ 18,850 list (≈ 22,600 incl. overhead) | **No (4.5×)** |
| S6 Fully AI-generated video, Kling 3.0 Turbo | 4,092 s × $0.11 | ≈ 41,450 list | **No (8×)** |

## 5. Budget configuration proposed for the ledger

| Budget | Cap | Notes |
|---|---|---|
| Global monthly | INR 5,000 | Hard cap; kill switch |
| Brand "Engineering Unseen" | INR 4,000 | Leaves INR 1,000 for experiments/benchmarks |
| Per master project | INR 900 | Covers one weekly package incl. retakes |
| Per scene | INR 60 | Stops runaway regeneration of a single scene |
| AI video seconds | 30 s/week | Enforced as a count, independent of price |

## 6. Revenue scenario (illustrative only, per BR §6)

Break-even views are shown **only as a scenario** using an owner-supplied RPM, and only once YouTube Partner Program eligibility is achieved (from 1 Feb 2027 new applicants need 8,000 watch hours in 365 days or 20M Shorts views in 90 days — [YouTube blog](https://blog.youtube/news-and-events/youtube-partner-program-updates-2027-new-opportunities-earn/)). No RPM is assumed by the software.

| Supplied long-form RPM (USD per 1,000 views) | Monthly views to cover S3 (≈ USD 37.2) |
|---|---|
| $1 | 37,200 |
| $3 | 12,400 |
| $6 | 6,200 |

Before YPP, revenue can come only from affiliate links, sponsorships, or own products; these should be tested from month 1 with clear disclosures.

## 7. Cost controls that the software enforces

- Estimate → reserve → call → settle for every paid call (ADR-0009). No reservation ⇒ no call.
- Cache key reuse: identical requests are free.
- Per-scene regeneration rather than whole-video regeneration.
- AI-video seconds cap independent of price changes.
- Kill switches (global, brand, destination).
- Monthly reconciliation against provider invoices; differences > 5% flagged.
- No automatic plan upgrades, top-ups or subscriptions (BR §6).
