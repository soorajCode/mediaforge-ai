# MediaForge AI — Incremental implementation plan, backlog and test strategy

**Status:** Proposed · 19 Dec 2026 · Requires owner approval before Increment 1 starts.

Principles: smallest end-to-end slice first; every increment runs in **mock mode at zero cost**; no paid call before the owner approves a cost estimate; no increment starts until the previous increment's acceptance criteria are reviewed with the owner (BR §14.8).

## 1. Sequence at a glance

```mermaid
gantt
    title Proposed sequence (effort in focused engineering days, not calendar dates)
    dateFormat X
    axisFormat %s
    section Foundation
    Inc 1 Skeleton, brand, backlog, jobs, ledger      :i1, 0, 8
    section Editorial
    Inc 2 Research, script, fact-check, storyboard    :i2, after i1, 7
    Inc 2.5 Local benchmark spike                     :i25, after i2, 2
    section Media
    Inc 3 Media factory (short first, then master)    :i3, after i25, 10
    Inc 4 Variants, export packages, approvals        :i4, after i3, 6
    section Pilot (90 days, manual publishing)
    Pilot weeks 1-13                                   :milestone, after i4, 0
    Inc 5 YouTube connector (during pilot)            :i5, after i4, 4
    Inc 6 Metrics import, P&L (before pilot day 30)   :i6, after i4, 4
    section Gated
    Inc 7+ Scale / mobile / API (go-no-go)            :crit, i7, after i6, 1
```

Total to pilot start: **≈ 33 engineering days** (Estimate, ±30%).

## 2. Increments and measurable acceptance criteria

### Increment 1 — Skeleton, brand, backlog, durable jobs and budget ledger

Scope: repository, tooling, FastAPI app with `/api/v1` from the OpenAPI draft (brands, destination accounts, topics, usage), SQLite + Alembic, workflow/audit service, job runner, budget ledger, mock providers, minimal React Studio (backlog, budget, jobs), independent mock client, capability profiles for YouTube/Instagram/Facebook entered from official docs with `verified_at`.

| # | Acceptance criterion | How it is verified |
|---|---|---|
| 1.1 | One brand, 3 destination accounts (manual mode) and **25 distinct topics** persist across restart | Integration test restarts app on same DB file; Studio demo |
| 1.2 | Each topic has evidence or explicit `null` markers; no zero substituted for unknown | Unit test on scorer: null component ⇒ excluded and `coverage < 1` |
| 1.3 | Score = documented weighted formula; weights snapshot stored; override requires reason | Unit + API test |
| 1.4 | Duplicate detection: exact/near-exact (rapidfuzz ≥ 92) and semantic (cosine ≥ configurable, default 0.85) on a labeled fixture of 60 topic pairs: **precision ≥ 0.9, recall ≥ 0.8** | Fixture-based test |
| 1.5 | Invalid state transitions rejected; every valid one writes exactly one audit event | Hypothesis stateful test (≥ 500 random sequences) |
| 1.6 | Budget: 50 concurrent reservations against a cap never exceed it; kill switch blocks all | Concurrency test with threads + 2 processes |
| 1.7 | Job runner: worker killed mid-step (SIGKILL) resumes on restart without duplicating a completed mock "paid" step | Crash test using subprocess |
| 1.8 | Idempotency: same key+body ⇒ same resource; same key+different body ⇒ 409 | API tests on every POST |
| 1.9 | Contract: implementation matches `openapi.yaml`; Schemathesis finds no 5xx in 1,000 generated requests | CI |
| 1.10 | Independent mock client (separate package, uses only the generated client) creates a brand and lists topics | CI E2E |
| 1.11 | Second synthetic owner cannot read the first owner's objects via any endpoint | Authz test |
| 1.12 | `make dev` starts api + worker + web; `make test` green on macOS; README documents commands | Manual + CI |

### Increment 2 — Research, script, fact-check and storyboard (pilot topic: How a Turbocharger Works)

| # | Acceptance criterion | Verification |
|---|---|---|
| 2.1 | ≥ 8 sources captured with snapshot text + SHA-256, URL, title, publisher, access date | Integration test (recorded HTTP) |
| 2.2 | Script 900–1,500 words (6–10 min at 150 wpm), with hook, sections, conclusion | Schema + length validator |
| 2.3 | Every high-importance claim has ≥ 1 support whose quoted span exists verbatim in a snapshot; **0 fabricated references** on the fixture set | Deterministic checker; seeded-fabrication test must be caught 100% |
| 2.4 | Fact-check report lists supported / contradicted / uncertain / unsupported; script cannot be approved with unsupported high-importance claims | State guard test |
| 2.5 | Storyboard: every scene has narration, est. duration, shot_type, visual brief, sources; sum of durations within ±10% of target | Validator |
| 2.6 | 3 short plans with distinct hooks; pairwise semantic similarity of hooks < 0.8 | Embedding check |
| 2.7 | Production cost estimate shown before storyboard approval; approval blocked if estimate > remaining budget | API test |
| 2.8 | Owner script edits recorded with edit ratio (creator-contribution evidence) | Unit test |
| 2.9 | Whole increment runs in mock mode with recorded LLM fixtures; live mode cost for one script ≤ INR 250 (ledger) | Ledger report |

### Increment 2.5 — Local benchmark spike (2 days, throwaway code allowed)

Measure on the owner's M1 Pro the targets in [local-vs-cloud.md](../architecture/local-vs-cloud.md#what-the-benchmark-spike-increment-25-must-measure). Output: a short report and router configuration. **Exit:** each capability marked local or cloud with numbers.

### Increment 3 — Local media factory

| # | Acceptance criterion | Verification |
|---|---|---|
| 3.1 | **First** a 45–60 s vertical proof-of-concept from the turbocharger storyboard; owner reviews before full master | Demo + approval record |
| 3.2 | Master MP4 16:9 1080p and ≥ 1 vertical 9:16 short; FFprobe confirms codec H.264, yuv420p, fps, resolution, duration within ±2% of manifest | Automated checks |
| 3.3 | Audio integrated loudness within ±1 LU of target, true peak ≤ −1 dBTP, no clipping | ffmpeg `ebur128` check |
| 3.4 | SRT + VTT generated; word timing error ≤ 150 ms on fixture; burned-in captions stay inside platform safe zones | Alignment fixture test; safe-zone mask test |
| 3.5 | ≥ 3 thumbnail/cover candidates per variant using brand template | Visual check + file test |
| 3.6 | At least 4 diagrams rendered from the starter Manim library and used for mechanism scenes | Storyboard validator: mechanism ⇒ diagram/footage |
| 3.7 | Regenerating one scene re-renders only affected variants; unchanged assets are cache hits (0 cost) | Ledger + cache-hit counters |
| 3.8 | Rights record present for every asset; render blocked if any asset lacks commercial permission for a target platform | Blocking check test |
| 3.9 | Mock render is deterministic: same manifest ⇒ same keyframe perceptual hashes (libx264 CI) | Golden test |
| 3.9b | Narration works with all three options on the same storyboard: local voice, one cloud TTS adapter (vendor chosen at config time), and owner-recorded audio per scene; switching option changes no pipeline code and re-renders only audio-dependent steps | Integration test per adapter (mock + recorded fixtures) |
| 3.10 | Paid-call path proven with one owner-approved live run: total ≤ approved estimate; ledger reconciles to provider usage within 5% | Ledger + invoice |

### Increment 4 — Variants, export packages and approvals

| # | Acceptance criterion | Verification |
|---|---|---|
| 4.1 | 3 distinct shorts + 1 master, packaged for YouTube (master + Shorts), Instagram Reels, Facebook Reels | Package validator against capability profiles |
| 4.2 | Each package: final media, cover, SRT/VTT, title, description, hashtags (where appropriate), AI-disclosure checklist, licence/attribution list, provenance JSON, copy-ready text | Schema test |
| 4.3 | Dashboard review: owner approves per render × destination; approval stores render hash, account, metadata hash, window | API + UI smoke test |
| 4.4 | Editing title or swapping a scene invalidates applicability of prior approval (new hash ⇒ no match) | Property test |
| 4.5 | Simulated renders cannot be approved for `public` or exported as destination packages | Guard test |
| 4.6 | Manual publication flow: `EXPORTED` → `MANUAL_PUBLISH_CONFIRMED` only with owner-entered URL; export never counted as publication | State test |
| 4.7 | Zero social credentials present; zero outbound calls to platform APIs during the demo | Network-deny test fixture |

**Owner pre-pilot task:** confirm the brand name and handle availability on YouTube, Instagram and Facebook (and domain, optional), create the accounts, and record them as manual-mode destination accounts.

**→ Pilot starts here.** Real spend begins only after this point, inside the approved budget.

### Increment 5 — YouTube connector (during pilot)

| # | Acceptance criterion | Verification |
|---|---|---|
| 5.1 | OAuth with least-privilege scope; token in Keychain; never logged | Log-scan test |
| 5.2 | Connector verifies the authorized channel ID equals the approval's destination before upload | Contract test (mock) + owner test channel |
| 5.3 | Upload with `privacyStatus` from approval (default private); visibility read back and recorded | Integration test on owner-approved test channel |
| 5.4 | Fault injection (timeouts, 5xx, expired token, missing scope, duplicate retry, cancel mid-upload) **never** yields a public video or two uploads | Property test with mock connector (≥ 1,000 random fault schedules) |
| 5.5 | Uncertain outcomes go to `UNKNOWN_REMOTE_STATUS` and require owner resolution | State test |

Meta connectors: only if manual publishing time > 2 h/week (measured) and access confirmed (ADR-0011).

### Increment 6 — Metrics and financial learning (deliver before pilot day 30)

| # | Acceptance criterion | Verification |
|---|---|---|
| 6.1 | Import YouTube Studio / Meta CSV exports and manual entries; platform-native metric names preserved; canonical mapping only where definitions match | Fixture CSVs |
| 6.2 | Observations at day 1/7/30 windows per post; freshness and source flags shown | Unit tests |
| 6.3 | Shared master cost allocated once (documented method), variants show marginal cost; no double counting (sum of allocations = total) | Property test |
| 6.4 | Monthly P&L: cost events, revenue events with estimated/pending/accrued/received status, FX and tax as separate fields | Report test |
| 6.5 | Suggestions cite computed facts only; labeled "hypothesis"; fixture data clearly marked simulated | Review |
| 6.6 | Optional: YouTube Analytics API read-only ingestion for the owner's channel | Integration test |

### Increment 7+ — Gated

Secondary platforms, website/newsletter, localization, Postgres/VPS, the generation API for third parties and the Flutter app (BR Inc. 7–9) start only after the pilot go/no-go review (§7) and a separate owner decision.

## 3. Prioritized backlog (Increment 1 detail)

| Pri | Item | Est. (days) |
|---|---|---|
| P0 | Repo scaffold: uv, ruff, mypy, pytest, import-linter, pre-commit, gitleaks, GitHub Actions (macOS + Linux, SQLite + Postgres matrix) | 0.75 |
| P0 | Settings, Keychain secrets, log redaction, owner token auth, loopback binding | 0.5 |
| P0 | SQLAlchemy models + Alembic baseline for Inc 1 tables; ULIDs; `owner_id` everywhere | 0.75 |
| P0 | Workflow service: transition table, guards, audit events | 0.75 |
| P0 | Job runner: claim/lease/heartbeat/checkpoint/retry/cancel; crash test | 1.5 |
| P0 | Finance: budgets, reserve/settle/release, kill switches, usage endpoint; concurrency test | 1 |
| P0 | Idempotency middleware with request hashing | 0.5 |
| P0 | Brands, destination accounts, capability profiles (YouTube/IG/FB, manually verified) | 0.5 |
| P0 | Topics: evidence model, scorer, dedupe (rapidfuzz + local embeddings), override | 1 |
| P1 | Demand signal fetchers: Wikipedia Pageviews API, YouTube Data API search (optional key; null if absent) | 0.5 |
| P1 | `propose_angles` LLM function with mock + recorded fixtures | 0.5 |
| P1 | Studio: backlog table, topic detail with score explanation, budget page, jobs page | 1.5 |
| P1 | Mock client package + generated TS client + E2E test | 0.5 |
| P2 | Nightly backup command + restore drill doc | 0.25 |

## 4. Test strategy

```mermaid
flowchart TB
    U[Unit: pure domain logic<br/>scoring, transitions, money, manifest builder] --> P[Property-based: Hypothesis<br/>state machines, ledger, approval invariant]
    P --> I[Integration: real SQLite and Postgres,<br/>worker subprocess, crash/restart]
    I --> C[Contract: Schemathesis vs OpenAPI;<br/>shared adapter/connector contract suites]
    C --> M[Media golden tests: ffprobe, loudness,<br/>keyframe perceptual hashes, safe zones]
    M --> E[E2E: independent mock client, full pipeline in mock mode;<br/>a few Playwright Studio smoke tests]
    E --> L[LLM evals offline: recorded fixtures,<br/>fabrication-detection and claim-coverage metrics]
    L --> S[Security: SSRF, path traversal, authz cross-owner,<br/>log redaction, secret scanning, dependency audit]
```

| Layer | Tooling | Runs | Notes |
|---|---|---|---|
| Unit | pytest | every commit | Domain modules ≥ 90% line coverage; overall ≥ 80% |
| Property | Hypothesis (incl. `RuleBasedStateMachine`) | every commit | Invariants in domain-model §5 are each one property |
| Integration | pytest + temp DB + subprocess worker | every commit | SQLite and Postgres matrix |
| Crash/recovery | SIGKILL worker at random step boundaries | every commit (fast) + nightly (long) | Asserts no duplicate paid step, no lost checkpoint |
| Concurrency | threads + multiprocess against ledger | every commit | Cap never exceeded |
| Contract (API) | Schemathesis, oasdiff for breaking changes | every PR | Contract is source of truth |
| Contract (adapters/connectors) | Shared parametrized suite; recorded HTTP (respx) for cloud adapters | every PR | Live provider tests only on demand with owner approval and a spend cap |
| Media | ffprobe JSON assertions, `ebur128`, perceptual hash (imagehash) of keyframes, safe-zone masks | every PR (short fixtures, ≤ 20 s) | libx264 in CI for determinism |
| LLM evaluation | Fixture topics with known facts; seeded fabricated citations; metrics: fabrication catch rate (must be 100%), claim coverage (≥ 95% of high-importance claims supported), script length/structure | on prompt/model change | No live LLM in normal CI |
| E2E | Mock client runs full pipeline (topic → export package) in mock mode | every PR | Proves Studio decoupling (BR §11) |
| UI | Playwright, 5–8 smoke flows | nightly | Not exhaustive by design |
| Security | Custom SSRF/path tests, cross-owner authz test, log-redaction test, gitleaks, pip-audit, npm audit | every PR | |
| Local-only | MLX/mflux/Kokoro adapters (`@pytest.mark.apple_silicon`) | on demand on the Mac | Skipped on Linux CI |

## 5. Definition of done (every increment)

Acceptance criteria demonstrated to the owner; CI green; README updated with exact commands; limitations listed; cost incurred reported from the ledger; simulated vs real outputs clearly marked; ADRs updated if a decision changed.

## 6. Commands the owner will run (target for end of Increment 1)

```bash
make setup        # uv sync, npm ci, alembic upgrade head, create owner token in Keychain
make dev          # api (127.0.0.1:8000) + worker + Studio (127.0.0.1:5173), mock mode by default
make test         # full local suite (skips Apple-Silicon-only tests unless MF_APPLE=1)
make demo-inc1    # seeds brand, 3 destinations, 25 topics; prints scored backlog
make backup       # online SQLite backup + asset manifest to $MF_BACKUP_DIR
```

## 7. Pilot go / no-go criteria

Proposed defaults for the 90-day pilot; the owner should adjust them before the pilot starts. Reviewed at day 45 (early warning) and day 90 (decision).

| Dimension | Continue if… | Pause / pivot if… |
|---|---|---|
| Output | ≥ 10 masters and ≥ 30 shorts published | < 6 masters |
| Quality | 0 uncorrected factual errors reported; all published items passed every blocking check | Any rights strike or repeated factual errors |
| Cost | Average monthly spend ≤ INR 4,000; cost per weekly package ≤ INR 900 | > INR 5,000 in any month (software prevents) or cost/package > INR 1,200 |
| Owner time | ≤ 8 h/week averaged over the last 4 weeks | > 10 h/week |
| Demand (long-form) | Average view duration ≥ 35% on masters; rising 30-day watch hours trend; ≥ 1,500 total watch hours by day 90 | < 500 total watch hours and flat trend |
| Revenue path | ≥ 1 non-ad revenue channel live (affiliate/newsletter) with disclosures | None attempted |

Mobile app / developer API (BR Inc. 8–9) are considered only if the pilot result is "continue" **and** the owner separately approves a product hypothesis with its own demand evidence.
