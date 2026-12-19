# MediaForge AI — Architecture (Increment 0 proposal)

**Status:** Proposed, awaiting owner approval · **Date:** 19 Dec 2026 · **Baseline:** BUSINESS_REQUIREMENTS.md v1.2

Related documents:
- [Business requirements review](../business/requirements-review.md) — feasibility, challenged assumptions, proposed baseline changes
- [Local vs cloud AI evaluation](local-vs-cloud.md)
- [Domain model and state machines](domain-model.md)
- [OpenAPI v1 draft](../api/openapi.yaml)
- [Architecture decision records](decisions/)
- [Cost model](../business/cost-model.md)
- [Implementation plan, backlog and test strategy](../business/implementation-plan.md)

---

## 1. Architectural drivers

| Driver | Consequence |
|---|---|
| Owner is one person with ~7 h/week of review time | Optimize for **few, high-value human gates**; everything else automatic and resumable |
| INR 5,000/month hard cap (≈ USD 45 usable after tax/FX) | Budget reservation before every paid call; local inference where it is cheap and good enough; mock mode costs nothing |
| Monetization depends on originality and accuracy | Evidence-backed scripts, diagram-first visuals, measurable creator contribution, version-bound approvals |
| Future clients (mobile, third parties) | Headless service behind a versioned OpenAPI contract from Increment 1 |
| Runs on a MacBook first | Single process pair, SQLite, local filesystem; no Docker/Redis/Kubernetes required |
| Platform access is uncertain | Manual export is a first-class connector; live connectors are optional adapters |

## 2. System context

```mermaid
flowchart LR
    Owner([Owner / editor])
    subgraph MF[MediaForge platform]
      API[Headless API /api/v1]
    end
    Studio[Studio web UI<br/>React]
    Mock[Independent mock client<br/>contract tests]
    Mobile[Future Flutter app]:::future
    ThirdParty[Future third-party apps]:::future

    LLM[(LLM providers<br/>Anthropic / Google / local)]
    Media[(Media providers<br/>local FLUX, Kokoro, Whisper<br/>cloud TTS, image, video)]
    Sources[(Public sources<br/>Wikipedia, papers, gov data,<br/>licensed footage libraries)]
    Platforms[(YouTube / Instagram / Facebook<br/>official APIs or manual upload)]
    Signals[(Demand signals<br/>Wikipedia Pageviews,<br/>YouTube Data API)]

    Owner --> Studio --> API
    Mock --> API
    Mobile -.-> API
    ThirdParty -.-> API
    API --> LLM
    API --> Media
    API --> Sources
    API --> Signals
    API --> Platforms
    Owner -. manual upload with export package .-> Platforms

    classDef future stroke-dasharray: 5 5,color:#888;
```

## 3. Modular monolith

One repository, one Python package, **two processes** from the same codebase: `api` (FastAPI/uvicorn) and `worker` (job runner). They share a SQLite database (WAL mode) and a content-addressed asset store. Modules talk through Python interfaces and domain events recorded in the database; **only the API layer is public**.

```mermaid
flowchart TB
    subgraph api_proc[Process: api]
      Routers[HTTP routers + DTOs<br/>auth, idempotency, problem+json]
    end
    subgraph worker_proc[Process: worker]
      Runner[Job runner<br/>steps, checkpoints, leases]
    end

    subgraph modules[Domain modules - shared code]
      Catalog[catalog<br/>brands, destination accounts,<br/>capability profiles]
      Discovery[discovery<br/>topics, evidence, scoring, dedupe]
      Editorial[editorial<br/>sources, claims, scripts,<br/>storyboards, variants plan]
      MediaM[media<br/>provider ports + router,<br/>asset cache]
      Render[render<br/>shot manifest, FFmpeg builder,<br/>captions, thumbnails, ffprobe checks]
      Review[review<br/>automated checks, approvals]
      Distribution[distribution<br/>export packages, connectors,<br/>publications]
      Analytics[analytics<br/>metric observations, imports,<br/>experiments]
      Finance[finance<br/>budgets, reservations,<br/>cost & revenue ledger]
      Workflow[workflow<br/>state machines, audit log]
    end

    subgraph infra[Platform services]
      DB[(SQLite WAL<br/>SQLAlchemy + Alembic)]
      Store[(Asset store<br/>content-addressed FS)]
      Secrets[(Secrets<br/>macOS Keychain via keyring)]
    end

    Routers --> modules
    Runner --> modules
    modules --> DB
    MediaM --> Store
    Render --> Store
    Distribution --> Secrets
    MediaM --> Secrets
```

**Dependency rules (enforced with `import-linter` in CI):**
- `api` may import any module's *service* layer, never adapters.
- Modules may depend on `workflow`, `finance` and `media` ports; no module imports another module's repository/ORM layer.
- All state changes go through `workflow.transition()`; direct status writes fail a lint rule and a DB trigger check.
- Provider SDKs are imported only inside `media/adapters/*` and `distribution/connectors/*`.

## 4. End-to-end pipeline

```mermaid
flowchart LR
    T[Topic backlog<br/>scored, deduped] -->|owner gate 1:<br/>topic approval| R[Research<br/>source capture + snapshots]
    R --> S[Script draft<br/>LLM fn #2]
    S --> F[Claim extraction +<br/>verification<br/>LLM fn #3 + rules]
    F -->|owner gate 2:<br/>script approval| SB[Storyboard + 3 short plans<br/>LLM fn #4]
    SB -->|owner gate 3:<br/>storyboard + estimate| A[Asset generation<br/>diagrams, footage, stills,<br/>narration, music]
    A --> M[Render master 16:9<br/>FFmpeg]
    M --> V[Render shorts 9:16,<br/>covers, carousel]
    V --> C[Automated checks<br/>media, captions, rights,<br/>claims, policy checklist]
    C -->|owner gate 4:<br/>version-bound approval<br/>per destination| E[Export package<br/>or connector upload]
    E --> P[Manual publish confirmation<br/>or API reconciliation]
    P --> AN[Metrics day 1/7/30<br/>cost & revenue ledger]
    AN -. learning .-> T
```

Four human gates only. Each gate shows the owner a cost estimate for the next paid stage.

### 4.1 Where AI is used (and where it is not)

| Step | Implementation | Why |
|---|---|---|
| Topic scoring, dedupe, calendar | **Deterministic** weighted score + embeddings similarity | Explainable, testable (BR §3.2) |
| Angle ideation | LLM fn #1 `propose_angles` | Creative breadth |
| Source gathering | Deterministic fetchers (Wikipedia API, URLs the owner adds, search via LLM provider's web-search tool), SSRF-guarded | Provenance |
| Script | LLM fn #2 `draft_script` (structured: hook, sections, claims inline with source IDs) | Language quality |
| Fact-check | LLM fn #3 `verify_claims` + **deterministic rules**: every claim cites a captured source, quoted span exists in snapshot, numbers match | Prevent fabricated references |
| Storyboard + short-form plans | LLM fn #4 `plan_storyboard` (typed scenes) | Structure |
| Titles, descriptions, captions per destination | LLM fn #5 `write_destination_copy` + deterministic length/hashtag validators from capability profiles | Platform fit |
| Visual selection per scene | **Rules**: mechanism → diagram/footage; atmosphere → AI still; hero moment → AI video if within cap | Accuracy and cost |
| Rendering, captions, loudness, thumbnails composition | **Deterministic** FFmpeg/Pillow/Manim | Reproducible |
| Compliance checklist, rights, approvals, publishing | **Deterministic** | Safety |
| Analytics and P&L | **Deterministic**; LLM only to phrase suggestions from computed facts | No fabricated insights |

## 5. Durable jobs

A small DB-backed runner (ADR-0003). Every expensive operation is a **Job** made of **Steps**; each step is idempotent and checkpointed.

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant DB as SQLite
    participant W as Worker
    participant F as Finance
    participant P as Provider adapter

    C->>A: POST /projects/{id}/generation-jobs (Idempotency-Key)
    A->>DB: lookup key + request hash
    alt key seen, same hash
      A-->>C: 200 existing job
    else key seen, different hash
      A-->>C: 409 problem+json
    else new
      A->>DB: insert Job(QUEUED) + steps plan
      A-->>C: 202 {job_id, status_url, estimate}
    end
    loop worker poll (lease 60 s, heartbeat)
      W->>DB: claim next runnable step (UPDATE ... WHERE lease expired)
      W->>F: reserve(upper_bound_cost)  [BEGIN IMMEDIATE]
      alt over cap / kill switch
        F-->>W: denied, step WAITING_BUDGET
      else reserved
        W->>P: submit(request, provider_idempotency_key)
        P-->>W: result or provider job ref
        W->>DB: store asset (hash), checkpoint step DONE
        W->>F: settle(actual) or release
      end
    end
    C->>A: GET /jobs/{id}
    A-->>C: stage-level progress, errors, result links
```

Crash/restart: a step whose lease expired is re-claimed. If it was a paid remote call with a provider job reference, the worker **reconciles** (polls the provider) before resubmitting. If the provider has no reference and no idempotency support, the step moves to `NEEDS_REVIEW` rather than paying twice.

## 6. Publication safety

The publishing invariant, checked inside one transaction that creates a `PublicationAttempt`:

> A variant may be uploaded or published to destination account *D* only if an unrevoked `Approval` exists whose `render_sha256`, `destination_account_id`, `metadata_sha256` and `visibility` equal the request, the current time is inside the approval window, neither the brand nor *D* is paused, the global kill switch is off, and no other non-failed attempt exists for the same (approval, destination).

```mermaid
sequenceDiagram
    participant O as Owner
    participant API
    participant WF as Workflow/approvals
    participant Q as Job runner
    participant YT as Connector (e.g. YouTube)

    O->>API: POST /approvals {variant_id, render_sha256, destination_account_id, metadata_sha256, visibility: private, window}
    API->>WF: record approval (immutable)
    O->>API: POST /publications {approval_id} (Idempotency-Key)
    API->>WF: check invariant in txn, create PublicationAttempt QUEUED
    Q->>YT: verify authorized account == approval account
    Q->>YT: upload (privacyStatus from approval, tag = attempt id)
    alt timeout / uncertain
      Q->>YT: reconcile by listing recent uploads for attempt tag
      alt found
        Q->>WF: PUBLISHED_PRIVATE (evidence)
      else not found or ambiguous
        Q->>WF: UNKNOWN_REMOTE_STATUS (owner must resolve, no retry)
      end
    else success
      Q->>YT: read back visibility
      Q->>WF: PUBLISHED_PRIVATE / PUBLISHED (evidence: remote id, URL, response hash)
    end
```

Any material edit (new render hash or metadata hash) makes the old approval inapplicable by construction. Live content is never auto-deleted, edited or reposted (BR §4.2).

## 7. Provider abstraction

```python
# media/ports.py (illustrative, not implementation)
class MediaProvider(Protocol):
    id: str                       # "flux2-klein-4b-local", "elevenlabs-v3", "veo-3.1-lite", "mock-image"
    capability: Capability        # IMAGE | TTS | VIDEO_FROM_IMAGE | MUSIC | LLM | EMBEDDING | ALIGNMENT
    license: LicenseTerms         # commercial_use, attribution, permitted destinations, terms URL, verified_at
    def estimate(self, req: MediaRequest) -> CostEstimate: ...        # upper bound, currency, basis
    def submit(self, req: MediaRequest, idem_key: str) -> ProviderRef: ...
    def poll(self, ref: ProviderRef) -> ProviderStatus: ...
    def fetch(self, ref: ProviderRef) -> MediaResult: ...             # bytes + provider metadata
```

- **Cache key** = SHA-256 of (provider id, model version, normalized parameters, prompt, seed, input asset hashes). Identical requests reuse the stored asset at zero cost.
- **Router** chooses a provider from the generation profile (quality tier, max cost, local-first) and the remaining budget; configuration lives in the DB, not code.
- **Mock adapters** return deterministic fixtures (solid-colour stills with scene labels, sine-tone narration with correct durations) so the whole pipeline runs offline and free.
- Connectors (`distribution/connectors/*`) follow the same pattern with BR §4.1's contract; each declares capabilities and the runner refuses calls to unsupported ones.

## 8. Security boundaries

```mermaid
flowchart LR
    subgraph Untrusted
      Web[Fetched web pages,<br/>PDFs, transcripts]
      LLMOut[LLM outputs]
      Uploads[Future user uploads]
      Remote[Platform/provider responses]
    end
    subgraph Trusted_core[Trusted core]
      Validators[Pydantic schemas +<br/>allow-lists]
      WF[Workflow + approvals]
      Ledger[Budget ledger]
    end
    subgraph Secrets_zone[Secrets]
      KC[macOS Keychain<br/>provider keys, OAuth tokens]
    end
    Web -->|SSRF guard, size/type limits,<br/>text extraction only| Validators
    LLMOut -->|structured output,<br/>no tool self-grant| Validators
    Uploads -->|type sniffing, size cap,<br/>safe names, quarantine| Validators
    Remote --> Validators
    Validators --> WF
    WF --> Ledger
    KC -->|read only by adapters| Trusted_core
```

Controls (pilot scope):
- API bound to `127.0.0.1` only; bearer token for the owner (generated at install, stored in Keychain). Never exposed to the internet (BR §8.3).
- Secrets in macOS Keychain via `keyring`; `.env` only for non-secret config. Log redaction filter + test that greps logs for known secret patterns.
- Outbound fetcher: HTTPS only, DNS resolved and checked against private/link-local ranges on every redirect, size and content-type caps, no credentials forwarded.
- FFmpeg invoked with argument lists (never `shell=True`); file paths are store-generated, never user-supplied.
- Fetched content and LLM outputs are data: LLM functions have **no tools that mutate state**; their outputs are validated, then a deterministic service decides.
- Every table has `owner_id` (single value now) so tenant isolation tests can be added before any multi-user deployment.
- Backups: nightly `sqlite3 .backup` + asset manifest to external drive; documented restore drill.

## 9. Deployment stages

```mermaid
flowchart LR
    subgraph S1[Stage 1: Pilot - MacBook]
      a1[api + worker processes]
      a2[(SQLite)]
      a3[(Local asset store)]
    end
    subgraph S2[Stage 2: Private mobile pilot - only after go/no-go]
      b1[Small VPS or managed container]
      b2[(Postgres)]
      b3[(Object storage +<br/>pre-signed URLs)]
      b4[HTTPS + OIDC]
    end
    subgraph S3[Stage 3: Commercial - conditional]
      c1[API instances]
      c2[Separate render workers]
      c3[(Managed Postgres)]
      c4[CDN, observability,<br/>billing, tenancy]
    end
    S1 -->|same code, config switch;<br/>Alembic migration to Postgres| S2 --> S3
```

The code keeps three seams so Stage 2 is configuration, not a rewrite: the `AssetStore` interface (local FS → S3-compatible), SQLAlchemy dialect portability (tested against Postgres in CI from Increment 1), and the `Authenticator` interface (static owner token → OIDC).

## 10. Recommended technology stack

| Layer | Choice | Licence | Why / alternatives rejected |
|---|---|---|---|
| Language/runtime | Python 3.12, `uv` for env and lockfile | — | Best AI/media ecosystem; `uv` is fast and reproducible |
| API | FastAPI + Pydantic v2 | MIT | Generates OpenAPI; typed DTOs |
| Persistence | SQLAlchemy 2 + Alembic, SQLite (WAL) → Postgres | MIT | BR baseline; CI also runs on Postgres |
| Jobs | **Own DB-backed runner** (~400 lines) | — | Needs budget reservation and approval checks inside steps. Celery/Redis is premature. Huey (SQLite backend) lacks step checkpoints. **DBOS Transact** (MIT) is an excellent fit but needs Postgres; revisit at Stage 2 (ADR-0003). |
| LLM access | Official SDKs (`anthropic`, `google-genai`) behind `LLMPort`, structured outputs into Pydantic | MIT/Apache | Small provider set; avoids a heavy proxy dependency. LiteLLM/PydanticAI considered and deferred. |
| Images (local) | `mflux` + FLUX.2 [klein] **4B** | MIT / Apache-2.0 | Commercial-safe; 9B variant is non-commercial |
| TTS | ElevenLabs (final) · Kokoro-82M via `mlx-audio`/`kokoro-mlx` (drafts) | commercial / Apache-2.0 | Quality where viewers notice, free where they don't |
| Alignment | `mlx-whisper` (or `faster-whisper` on Linux CI) | MIT | Word timestamps for captions |
| Diagrams/animation | **Manim Community** | MIT | Accurate, labeled engineering diagrams; code-reviewable |
| Composition | FFmpeg/FFprobe via a typed filtergraph builder; Pillow for text/thumbnail layers | LGPL/GPL build, HPND | Deterministic. MoviePy is slow for long renders; **Remotion** is free for ≤3-person orgs but its automator tier is $100/month minimum for a future commercial API, and adds a Node stack ([licence FAQ](https://www.remotion.dev/docs/license/faq)). |
| Embeddings | `sentence-transformers` small model (e.g. bge-small) + NumPy cosine; `rapidfuzz` for exact/near-exact | Apache/MIT | No vector DB needed at this scale |
| Web UI | React + Vite + TypeScript, TanStack Query, client generated from OpenAPI (`openapi-typescript`) | MIT | BR baseline; same contract the mobile app will use |
| Mobile (later) | Flutter with Dart client generated from the same OpenAPI | BSD | BR preference; deferred |
| Testing | pytest, Hypothesis (stateful), Schemathesis (contract fuzzing), respx/VCR-style recorded HTTP, Playwright (a few UI smoke tests) | MIT | See test strategy |
| Quality gates | ruff, mypy (strict on domain), import-linter, pip-audit, gitleaks | MIT | |
| Process mgmt (dev) | `honcho`/Procfile: `api`, `worker`, `web` | MIT | No Docker needed on the Mac |

### 10.1 Open-source projects reviewed and not adopted

| Project | What it is | Decision |
|---|---|---|
| Postiz (AGPL-3.0) | Self-hosted social scheduler with many connectors ([GitHub](https://github.com/gitroomhq/postiz-app)) | Rejected for pilot: needs Postgres + Redis + Temporal, AGPL obligations if offered as a service, and we publish ~4 items/week manually. Reconsider if secondary platforms are added. |
| MoneyPrinterTurbo, ShortGPT-style generators | Prompt → stock-footage short pipelines | Reference only; their "bulk shorts" design is what YouTube's inauthentic-content policy targets. |
| CrewAI / LangGraph / AutoGen | Agent orchestration frameworks | Rejected: five typed functions do not need orchestration (ADR-0005). |
| Celery + Redis | Distributed task queue | Rejected until measured queue needs exist (BR §8.3). |
| Local video models (Wan 2.2, LTX-2) | Open video generation | Rejected on M1 Pro: hours per second of video. |

## 11. Risk register

| # | Risk | Likelihood | Impact | Mitigation | Owner signal |
|---|---|---|---|---|---|
| R1 | Channel judged "inauthentic"/template content; demonetized or never admitted | Medium | High | Diagram-first original visuals, owner contribution metrics, varied templates, no AI human-expert persona, AI disclosure | YPP review outcome; policy changes |
| R2 | Demand too weak to reach 8,000 watch hours | High | High | Pre-agreed go/no-go thresholds; non-ad revenue from month 1; topic experiments | Day-30 watch time per video |
| R3 | Factual errors in published videos | Medium | High | Claim-level evidence, snapshot verification, owner gate 2, correction workflow (pinned comment + description update; never silent re-upload) | Comments flagging errors |
| R4 | Budget overrun from retries/duplicates | Low (with design) | Medium | Reservations, cache keys, idempotency, kill switch, concurrency tests | Ledger vs provider invoices |
| R5 | Provider price/model changes or deprecation (e.g. Sora 2 API sunset Sep 2026) | High | Medium | Ports + router config; mock path; capability verified_at dates | Monthly price review |
| R6 | Platform API access denied or changed | Medium | Low (manual export exists) | Manual export first-class | — |
| R7 | Music/footage licence violation across platforms | Medium | High | Per-asset rights record with permitted destinations; blocking check | Claims/strikes |
| R8 | Owner time exceeds ~8 h/week | Medium | High | Measure per gate; reduce cadence before quality | Time log in Studio |
| R9 | Local hardware insufficient for image throughput | Low | Low | Router falls back to cloud image (~INR 600/month) | Spike measurements |
| R10 | Data loss on laptop | Low | High | Nightly backup + restore drill | Drill result |
| R11 | Scope creep into mobile/API before evidence | Medium | Medium | Gate in implementation plan; seams only | — |
| R12 | Prompt injection through fetched sources | Medium | Medium | Sources are data; LLM functions have no mutating tools; outputs validated | Security tests |

## 12. Approval requested

The owner is asked to approve: the architecture in this document, ADR-0001 to ADR-0014, the proposed baseline changes C1–C8 in the [requirements review](../business/requirements-review.md#6-proposed-changes-to-the-baseline-need-owner-acceptance), and the start of Increment 1 as defined in the [implementation plan](../business/implementation-plan.md).
