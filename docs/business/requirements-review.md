# MediaForge AI — Business requirements review (Increment 0)

**Baseline:** BUSINESS_REQUIREMENTS.md v1.2 (18 Dec 2026)
**Review date:** 19 Dec 2026
**Status:** For owner approval. Nothing in here changes the baseline until the owner accepts the proposed changes in §6.

Facts that can change (prices, platform rules, model performance) were checked on the review date and are cited. Anything not verified is labeled **Assumption** or **Estimate**.

---

## 1. Verdict in one paragraph

The core idea (one well-researched master story, adapted into several destination-specific products, measured by real data) is sound, and the requirements document is unusually careful about honesty, rights and approvals. The plan is **feasible technically**, but three assumptions are **not** safe and change the design: (1) fully AI-generated video does not fit an INR 5,000 budget and actively hurts the channel's selling point (technical accuracy); (2) YouTube's monetization bar for new channels roughly doubles on 1 Feb 2027 and Shorts revenue becomes unreachable for small channels, so the business must be built around long-form watch time and non-ad revenue; (3) the product family (Studio + Mobile + public API) is three businesses, and only the first is justified by evidence today. The recommended architecture keeps cheap seams for the other two and builds none of them.

---

## 2. Business feasibility

### 2.1 Platform monetization has moved against faceless AI channels

| Change | Source | Effect on MediaForge |
|---|---|---|
| YouTube renamed "repetitious content" to **inauthentic content** (July 2025) and on 16 Jul 2026 clarified three demonetizable categories: generic/template content "easily made with AI", emotionally manipulative content, and AI personas presenting as human experts on sensitive topics. | [TechCrunch, 20 Jul 2026](https://techcrunch.com/2026/07/20/youtube-clarifies-policies-around-ai-slop-and-upsetting-videos/), [Tubefilter, 13 Jul 2026](https://www.tubefilter.com/2026/07/13/youtube-inauthentic-content-monetization-policy-update/) | A templated pipeline is exactly what the policy targets. Each video needs visible original insight. The software must measure and record **meaningful creator contribution** (BR §3.6), and visual templates must vary. |
| From **1 Feb 2027**, new YPP applicants need **8,000** qualified watch hours in 365 days (was 4,000) **or 20M** Shorts views in 90 days (was 10M). Shorts ad revenue sharing needs **10M qualified Shorts views per 90 days**, even inside YPP. | [YouTube Official Blog, 10 Aug 2026](https://blog.youtube/news-and-events/youtube-partner-program-updates-2027-new-opportunities-earn/), [Digital Trends](https://www.digitaltrends.com/movies/youtube-just-doubled-the-grind-before-creators-can-start-making-ad-money/) | Shorts revenue is effectively off the table for this channel. Shorts are **discovery only**. 8,000 hours ≈ 150,000 views a year of an 8-minute video at 40% average view duration (**Estimate**). Expect 9–18 months before any YouTube ad revenue, if ever. |

**Recommendation:** Treat the 90-day pilot as a **demand and quality test, not a revenue test.** Add non-ad revenue from the start (affiliate links to engineering books/tools, a newsletter, later sponsorships), because those do not depend on YPP. Budget the pilot against a **12-month runway** (12 × INR 5,000 = INR 60,000 maximum at risk), and pre-agree the stop/continue criteria in [implementation-plan.md](implementation-plan.md#7-pilot-go--no-go-criteria).

### 2.2 Competitive position

The niche (how machines work) has strong incumbents whose visuals are hand-built 3D animations (e.g. Animagraffs, Branch Education, Lesics, Real Engineering). A faceless channel cannot beat them on production value with cheap AI video. It **can** compete on: topic breadth, depth of sourcing, speed of covering "why does X work this way" questions, and accurate, clearly labeled diagrams. The requirements already note that "generated mechanical cutaways" are not trustworthy (BR §3.3). That point should be promoted from a caveat to the **core visual strategy** (see ADR-0007).

### 2.3 Cadence and owner time

1 master + 3 shorts per week is achievable **only if** the owner's review time stays bounded. Estimated owner time per weekly package with the recommended pipeline (**Estimate**, to be measured in the pilot):

| Activity | Hours |
|---|---|
| Topic and angle approval | 0.5 |
| Script + fact-check review (the critical gate) | 1.5–2 |
| Storyboard / visual review | 1–1.5 |
| Final master + 3 shorts review | 1–1.5 |
| Manual publishing to 3 platforms (4 items) | 1 |
| Original contribution (own insight, corrections, voice notes) | 1–2 |
| **Total** | **6–8.5 h/week** |

If the owner cannot commit ~7 h/week, the cadence should start at **one master every two weeks** plus 3 shorts per week. The pipeline is the same; only the schedule changes.

### 2.4 Budget

INR 5,000 ≈ **USD 54** at 92.1 INR/USD ([InvestingCube, 17 Dec 2026](https://www.investingcube.com/cryptocurrency/usd-inr-forecast-rupee-pulls-back-from-96-78-peak-to-92-15/)). Foreign AI services price in USD **excluding taxes**; an India-based individual should expect GST on imported digital services plus card forex markup (**Assumption: +20% overhead; owner's accountant to confirm**). Usable budget is therefore ≈ **USD 45/month** of list-price spend. Full detail in [cost-model.md](cost-model.md).

| Visual approach | Monthly cost at this cadence | Fits cap? |
|---|---|---|
| Fully AI-generated video (Veo 3.1 Lite 720p, $0.05/s) | ≈ USD 205 / INR 18,900 | No (3.8×) |
| Fully AI-generated video (Kling 3.0 Turbo, ~$0.11/s) | ≈ USD 450 / INR 41,000 | No (8×) |
| **Recommended hybrid** (diagrams + licensed footage + AI stills + ≤30 s/week of AI video) | **≈ USD 30–37 / INR 2,780–3,430 incl. overhead** | **Yes, 31–44% headroom** |
| Mock-only / local-only development | INR 0 | Yes |

---

## 3. Product-scope assessment

| Product | Evidence today | Recommendation |
|---|---|---|
| MediaForge Studio (owner's tool) | Needed to run the pilot | **Build** (Increments 1–6) |
| MediaForge Mobile (creators) | None. Crowded market (InVideo, CapCut, Pictory, HeyGen, Canva). App-store billing, moderation and support are separate businesses. | **Defer** behind a go/no-go gate. Keep only seams: OpenAPI contract, async jobs, `owner_id` on every row, auth behind an interface. |
| MediaForge API (developers) | None | **Defer**, same seams. |

"Design for mobile now" therefore means: every Studio feature goes through the public `/api/v1` contract, jobs are asynchronous with polling, outputs are downloadable through short-lived URLs, and an independent mock client passes an end-to-end test (BR §11). It does **not** mean building tenancy, billing, OIDC, push notifications or a Flutter app before the pilot.

---

## 4. Requirements that should be simplified

| BR section | Issue | Proposed change |
|---|---|---|
| §7 Twelve logical agents | Twelve LLM roles invite agent-to-agent orchestration with no measurable benefit. | **Five typed LLM functions** (angle ideation, script draft, claim extraction + verification, storyboard/variant planning, destination copy). Everything else (strategy scoring, budget, scheduling, compliance checklists, rendering, metrics) is deterministic code. No agent framework. ADR-0005. |
| §9 Master lifecycle (11 states) | Mixes human gates with machine progress (ASSETS_READY, VARIANTS_READY are job progress, not business states). | **Project states hold only human gates** (6 + terminal). Machine progress lives in job steps. See [domain-model.md](../architecture/domain-model.md#state-machines). |
| §9 Variant lifecycle (13 states) | MONITORING is a schedule, not a state; EXPORT_READY/QUEUED fork is fine. | Keep the safety-relevant states; drop MONITORING; add `PUBLISHED_PRIVATE`. |
| §3.2 "Normalized demand evidence" | There is no free, official keyword-volume source. Scraping or unofficial autocomplete endpoints would breach BR §2. | Use free official signals only: Wikipedia Pageviews API (evergreen interest), YouTube Data API `search.list` (competition count and top-result age), manual evidence. Score stays explicit and nullable. |
| §3.2 Semantic dedupe | Could suggest a vector database. | Local sentence-embedding model + brute-force cosine in NumPy (hundreds of topics). No vector DB. |
| §4.3 Instagram/Facebook connectors | Instagram's API fetches media from a **public URL** ([Meta docs](https://developers.facebook.com/docs/instagram-platform/content-publishing/)); a laptop cannot serve that safely. Resumable upload exists only for Facebook Login for Business apps. | Manual export through the whole 90-day pilot. Build Meta connectors only if manual publishing time exceeds an agreed threshold, and then with short-lived pre-signed object-storage URLs. |
| §8 "LM Studio/MLX local LLM" | For this volume, cloud LLM spend is ≈ INR 1,000/month; a local 35B-class model on 32 GB is slower and weaker at fact-checking. | Cloud LLM for script and fact-check; local LLM optional for bulk, low-stakes tasks. Local inference is worth it for **images and draft TTS**, not text. See [local-vs-cloud.md](../architecture/local-vs-cloud.md). |
| §3.4 "text-to-video" adapters (Runway, Kling, Veo) | Building three paid video adapters before one is used is waste. | One image-to-video adapter (cheapest acceptable, likely Veo 3.1 Lite) behind the port, plus a mock. Others added only when a measured need appears. |

## 5. Gaps in the requirements

1. **Technical accuracy of visuals has no owner.** Add a diagram pipeline (Manim/SVG) and a rule: any visual that depicts a mechanism must be a labeled diagram or licensed real footage; AI imagery is limited to atmosphere and is never labeled as a technical depiction.
2. **Music licensing across platforms.** YouTube Audio Library tracks are licensed for YouTube; Meta's Sound Collection for Meta. A track must carry a per-destination permission list (BR §3.4 implies this; make it a blocking check).
3. **Narration voice is the product's most visible quality signal** and is unspecified. Decide: licensed stock voice from a commercial TTS provider (recommended) vs. local open model vs. owner's own voice (strongest originality signal; worth piloting on one video).
4. **Original creator contribution** must be measurable, not just a checkbox: record owner-authored script edits (diff %), owner-supplied insights, and corrections made at fact-check. This is the evidence trail for the inauthentic-content policy.
5. **Backups.** BR asks for restore procedures but no target. Propose: nightly SQLite online backup + asset manifest to an external drive; RPO 24 h, RTO 2 h; quarterly restore drill.
6. **Source capture.** Web pages change. Store a snapshot (text extract + hash) of each cited source at access time, so fact-check evidence remains verifiable.
7. **Taxes and payments.** GST on imported services and USD payouts are unmodeled; the ledger must store tax and FX as separate fields (no tax logic, per BR §6).
8. **Exit criteria.** BR §12 lists metrics but no thresholds. Proposed thresholds are in the implementation plan for the owner to adjust.

## 6. Proposed changes to the baseline (need owner acceptance)

| # | Change | Why |
|---|---|---|
| C1 | Visual strategy is **diagram- and footage-first**, AI video capped at ≈30 s/week | Budget and accuracy |
| C2 | Shorts are positioned as discovery; KPIs move to long-form watch time, retention and non-ad revenue | YPP changes from 1 Feb 2027 |
| C3 | Mobile and API products move behind a pilot go/no-go gate; only contract-level seams are built | No evidence of demand; cost |
| C4 | Twelve agents → five typed LLM functions | Determinism, testability, cost |
| C5 | Simplified state machines (human gates vs job progress) | Fewer invalid states, simpler tests |
| C6 | Manual export for all destinations through the 90-day pilot; YouTube connector after; Meta connectors conditional | Access risk, public-URL hosting gap |
| C7 | Add an **Increment 2.5 local benchmark spike** before media-factory work | "Measure before choosing" (BR §8) |
| C8 | Pre-agreed pilot stop/continue thresholds | Protect the budget |

## 7. Open questions for the owner

**Owner answers (19 Dec 2026):** (1) Yes, ~7 h/week of review is available; the weekly cadence stands. (2) Support **all three** narration options: licensed cloud voice, free local voice, and the owner's own recorded voice, selectable per project or per video. (3) Brand accounts and name availability are **not yet confirmed**; checking them is an owner task before the pilot starts (not a blocker for Increments 1–4, which use manual-mode destination profiles). (4) The design must be **AI-provider agnostic**: no provider account is assumed; every capability ships with a mock adapter and at least one swappable real adapter chosen at configuration time.

Original questions:

1. Can you commit ~7 hours/week to review? If not, start at one master every two weeks.
2. Narration: licensed commercial TTS voice (≈ INR 450–550/month), free local voice (Kokoro), or your own voice for some videos?
3. Do brand accounts on YouTube, Instagram and Facebook already exist? Is "Engineering Unseen" available on all three and as a domain?
4. Which AI provider accounts do you already have (Anthropic, Google AI Studio/Vertex, ElevenLabs)? The plan works with any, and with none in mock mode.
5. Where should the code live? Proposed: a new private GitHub repository plus a local clone on the MacBook.
6. Are you open to affiliate links and a newsletter from month 1, given ad revenue is unlikely before late 2027?
7. Please confirm or edit the pilot thresholds in the implementation plan §7.
