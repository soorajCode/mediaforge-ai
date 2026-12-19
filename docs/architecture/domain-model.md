# MediaForge AI — Domain model, data model and state machines

**Status:** Proposed · 19 Dec 2026

## 1. Ubiquitous language

| Term | Meaning |
|---|---|
| **Owner** | The account that owns data. One owner in the pilot; every row carries `owner_id` so multi-tenancy can be added later. |
| **Brand** | An editorial identity (e.g. Engineering Unseen): niche, audience, tone, visual identity, narrator, policy, schedule. |
| **Destination account** | One authorized social identity (a YouTube channel, an Instagram professional account, a Facebook Page) belonging to a brand. |
| **Capability profile** | Versioned, dated description of what a destination supports (formats, limits, publishing modes, disclosure fields), with the documentation URL and `verified_at`. Unknown = unsupported. |
| **Topic** | A backlog hypothesis with evidence and an explainable score. |
| **Project** | The aggregate for one piece of work. For the channel, a project of profile `documentary_master` is a master story. For the future API, a project of profile `generic_video` is a customer request. Same engine. |
| **Generation profile** | Reusable configuration: purpose, structure template, visual policy, quality tier, providers allowed, caps. Replaces hard-coded business logic per use case (BR §1.1). |
| **Source / Snapshot** | A cited document and the captured text + hash at access time. |
| **Claim** | A factual statement in a script, mapped to supporting source spans with a verdict. |
| **Script / Storyboard** | Immutable versions. A storyboard is an ordered list of **Scenes** (the shot manifest). |
| **Asset** | Immutable, content-addressed media (image, clip, narration, music, diagram, caption file) with provenance and rights. |
| **Variant** | A destination-specific product derived from scenes (master 16:9, short 9:16, carousel, cover). |
| **Render** | Immutable output file of a variant, identified by SHA-256. |
| **Check result** | Output of an automated or human review module, bound to a render. |
| **Approval** | Immutable owner decision bound to (render hash, destination account, metadata hash, visibility, window). |
| **Publication attempt** | One try to deliver an approved render to one destination (API or manual), with evidence. |
| **Job / Step** | Durable unit of asynchronous work and its checkpointed steps. |
| **Reservation / Cost event / Revenue event** | Ledger entries. |
| **Audit event** | Every state transition: actor, time, from/to, version, reason, evidence, correlation ID. |

## 2. Entity-relationship model

```mermaid
erDiagram
    OWNER ||--o{ BRAND : owns
    BRAND ||--o{ DESTINATION_ACCOUNT : has
    DESTINATION_ACCOUNT }o--|| CAPABILITY_PROFILE : "uses version"
    BRAND ||--o{ TOPIC : backlog
    TOPIC ||--o{ EVIDENCE : supported_by
    TOPIC ||--o{ SCORE_CARD : scored_as
    TOPIC ||--o| PROJECT : becomes
    GENERATION_PROFILE ||--o{ PROJECT : configures
    PROJECT ||--o{ SOURCE : cites
    SOURCE ||--|| SOURCE_SNAPSHOT : captured_as
    PROJECT ||--o{ SCRIPT_VERSION : drafts
    SCRIPT_VERSION ||--o{ CLAIM : contains
    CLAIM ||--o{ CLAIM_SUPPORT : verified_by
    CLAIM_SUPPORT }o--|| SOURCE_SNAPSHOT : quotes
    PROJECT ||--o{ STORYBOARD_VERSION : plans
    STORYBOARD_VERSION ||--o{ SCENE : orders
    SCENE }o--o{ ASSET : uses
    ASSET ||--|| RIGHTS_RECORD : licensed_by
    PROJECT ||--o{ VARIANT : produces
    VARIANT }o--o{ SCENE : derived_from
    VARIANT ||--o{ RENDER : rendered_as
    RENDER ||--o{ CHECK_RESULT : checked_by
    RENDER ||--o{ APPROVAL : approved_in
    APPROVAL }o--|| DESTINATION_ACCOUNT : for
    APPROVAL ||--o{ PUBLICATION_ATTEMPT : authorizes
    PUBLICATION_ATTEMPT ||--o| PLATFORM_POST : results_in
    PLATFORM_POST ||--o{ METRIC_OBSERVATION : measured_by
    PROJECT ||--o{ JOB : runs
    JOB ||--o{ JOB_STEP : checkpoints
    JOB_STEP ||--o| BUDGET_RESERVATION : reserves
    BUDGET_RESERVATION ||--o{ COST_EVENT : settles_to
    BRAND ||--o{ BUDGET : capped_by
    PLATFORM_POST ||--o{ REVENUE_EVENT : earns
    EXPERIMENT }o--o{ VARIANT : tests
```

## 3. Key attributes (data model sketch)

All tables: `id` (ULID text), `owner_id`, `created_at` (UTC), `updated_at`; immutable tables have no `updated_at` and are insert-only (enforced by repository layer + SQLite trigger).

| Table | Notable columns | Notes |
|---|---|---|
| `brand` | name, niche, audience, languages[], pillars[], tone, visual_identity (JSON), narrator_policy, editorial_policy, timezone (default `Asia/Kolkata`), paused | |
| `destination_account` | brand_id, platform, handle, remote_account_id (nullable), connection_mode (`manual`/`api`), token_ref (Keychain key, never the token), scopes[], paused, last_verified_at | Credentials isolated per account |
| `capability_profile` | platform, version, doc_urls[], verified_at, verified_by, spec (JSON: codecs, aspect ratios, duration/size limits, caption/title limits, hashtags, disclosure fields, publish modes, draft support, rate limits) | Immutable versions; stale (>90 days) profiles block API publishing |
| `topic` | brand_id, title, angle, pillar, status, embedding (BLOB), duplicate_of (nullable) | |
| `evidence` | topic_id, kind (`wikipedia_pageviews`, `youtube_search`, `manual`, …), value (nullable), unit, window, source_url, observed_at, quality (`actual`/`estimated`/`manual`) | Null = unknown, never zero |
| `score_card` | topic_id, weights (JSON snapshot), components (JSON, each nullable), total, explanation, override_total, override_reason, override_by | |
| `generation_profile` | name, purpose, structure (JSON), visual_policy (JSON), quality_tier, allowed_providers[], max_cost_per_job, max_ai_video_seconds | |
| `project` | brand_id (nullable for generic), topic_id, profile_id, title, status, language, target_duration_s | |
| `source` / `source_snapshot` | url, title, publisher, accessed_at, licence / text_sha256, text (compressed), extract_method | |
| `script_version` | project_id, version, body (JSON sections), author (`llm`/`owner`), parent_version, owner_edit_ratio | Creator-contribution evidence |
| `claim` / `claim_support` | script_version_id, text, importance, verdict (`supported`/`contradicted`/`uncertain`/`unsupported`) / snapshot_id, quoted_span, char_range, checker (`rule`/`llm`/`owner`) | |
| `scene` | storyboard_version_id, order, narration, est_duration_s, shot_type (`diagram`/`footage`/`ai_still`/`ai_video`/`title`), visual_brief, motion, caption_req, source_ids[] | |
| `asset` | kind, sha256, mime, duration_s, width, height, provider_id, model_version, prompt, seed, params (JSON), cache_key, generated_at, cost_event_id | Immutable |
| `rights_record` | asset_id, licence_type, licensor, licence_url, attribution_text, commercial_ok, permitted_destinations[], expires_at, evidence_path | Blocking check input |
| `variant` | project_id, kind (`master_16x9`, `short_9x16`, `carousel`, `cover`, `thumbnail`), target_platforms[], hook, status | |
| `render` | variant_id, version, sha256, path, ffprobe (JSON), loudness_lufs, captions_paths, is_simulated | `is_simulated` distinguishes mock output (BR §11) |
| `check_result` | render_id, module, status (`pass`/`warn`/`fail`), details (JSON), checked_at | |
| `approval` | render_id, render_sha256, destination_account_id, metadata (JSON), metadata_sha256, visibility (`private`/`unlisted`/`public`/`manual_export`), window_start, window_end, approved_by, revoked_at | Immutable except `revoked_at` |
| `publication_attempt` | approval_id, mode (`api`/`manual`), status, idempotency_key, remote_id, remote_url, evidence (JSON), confirmed_by | One active attempt per (approval, destination) — unique partial index |
| `platform_post` | destination_account_id, remote_id, url, published_at, visibility | |
| `metric_observation` | platform_post_id, metric_native_name, canonical_name (nullable), value, unit, window_start/end, source (`api`/`csv`/`manual`), quality, fetched_at | Native definitions retained |
| `job` / `job_step` | project_id, kind, status, idempotency_key, request_sha256, error (problem JSON) / name, order, status, attempts, lease_until, checkpoint (JSON), provider_ref | |
| `budget` | scope (`global`/`brand`/`project`), period (`YYYY-MM`), cap_minor, currency, kill_switch | |
| `budget_reservation` | budget_id, job_step_id, amount_upper_minor, status (`held`/`settled`/`released`) | |
| `cost_event` / `revenue_event` | amount_minor, currency, fx_rate, tax_minor, category, provider/source, status (`estimated`/`pending`/`accrued`/`received`), statement_ref | Money as integers in minor units |
| `audit_event` | entity_type, entity_id, from_state, to_state, actor, reason, evidence (JSON), correlation_id, at | Insert-only |

## 4. State machines

Principle: **project states are human gates**; machine progress (assets generating, rendering) is shown through job steps. All transitions run through `workflow.transition(entity, to, actor, reason, evidence)` which checks the table below, authorization, and guards, and writes an `audit_event` in the same transaction.

### 4.1 Project (master story)

```mermaid
stateDiagram-v2
    [*] --> TOPIC_PROPOSED
    TOPIC_PROPOSED --> TOPIC_APPROVED: owner gate 1
    TOPIC_APPROVED --> SCRIPT_IN_REVIEW: research + draft + fact-check job done
    SCRIPT_IN_REVIEW --> SCRIPT_APPROVED: owner gate 2 [no unsupported important claims]
    SCRIPT_IN_REVIEW --> TOPIC_APPROVED: owner requests redraft
    SCRIPT_APPROVED --> STORYBOARD_APPROVED: owner gate 3 [estimate within remaining budget]
    STORYBOARD_APPROVED --> IN_PRODUCTION: production job started
    IN_PRODUCTION --> READY_FOR_REVIEW: master + variants rendered and checked
    READY_FOR_REVIEW --> COMPLETED: all planned variants approved or dropped
    READY_FOR_REVIEW --> IN_PRODUCTION: scene regeneration requested
    TOPIC_PROPOSED --> CANCELED
    TOPIC_APPROVED --> ON_HOLD
    SCRIPT_APPROVED --> ON_HOLD
    STORYBOARD_APPROVED --> ON_HOLD
    ON_HOLD --> TOPIC_APPROVED
    IN_PRODUCTION --> ON_HOLD: budget exhausted / kill switch
    ON_HOLD --> CANCELED
    COMPLETED --> [*]
    CANCELED --> [*]
```

Mapping to BR §9: DISCOVERED/RESEARCHED → `TOPIC_PROPOSED`; FACT_CHECKED folded into the `SCRIPT_APPROVED` guard; ASSETS_READY/MASTER_RENDERED/VARIANTS_READY → job steps under `IN_PRODUCTION`; MASTER_REVIEWED → `READY_FOR_REVIEW`.

### 4.2 Variant and publication

```mermaid
stateDiagram-v2
    [*] --> PLANNED
    PLANNED --> RENDERED: render step done
    RENDERED --> CHECKS_FAILED: any blocking check fails
    CHECKS_FAILED --> RENDERED: re-render (new render version)
    RENDERED --> CHECKS_PASSED: all blocking checks pass
    CHECKS_PASSED --> APPROVED: version-bound approval for >=1 destination
    CHECKS_PASSED --> REJECTED: owner rejects
    APPROVED --> RENDERED: material edit (new hash) - approvals no longer match
    APPROVED --> CANCELED
    REJECTED --> [*]
    CANCELED --> [*]
    APPROVED --> [*]: per-destination lifecycle continues in PublicationAttempt
```

```mermaid
stateDiagram-v2
    direction LR
    [*] --> QUEUED: invariant satisfied (txn)
    QUEUED --> CANCELED: owner cancels / approval revoked / paused
    QUEUED --> UPLOADING
    UPLOADING --> REMOTE_PROCESSING
    UPLOADING --> UNKNOWN_REMOTE_STATUS: timeout / ambiguous
    UNKNOWN_REMOTE_STATUS --> REMOTE_PROCESSING: reconciliation found upload
    UNKNOWN_REMOTE_STATUS --> FAILED: reconciliation proves absence + owner confirms
    REMOTE_PROCESSING --> PUBLISHED_PRIVATE: visibility read back = private/unlisted
    REMOTE_PROCESSING --> PUBLISHED: visibility read back = public (only if approval visibility = public)
    UPLOADING --> FAILED: definite error (4xx, scope missing, token expired)
    [*] --> EXPORTED: mode = manual, package generated
    EXPORTED --> MANUAL_PUBLISH_CONFIRMED: owner confirms with URL/evidence
    FAILED --> [*]
    CANCELED --> [*]
    PUBLISHED --> [*]
    PUBLISHED_PRIVATE --> [*]
    MANUAL_PUBLISH_CONFIRMED --> [*]
```

Rules:
- Retrying from `UNKNOWN_REMOTE_STATUS` directly to `UPLOADING` is **not a valid transition**.
- `EXPORTED` never implies publication (BR §9).
- Each destination has its own attempt; failure on one never changes another.
- Metrics collection is a schedule on `platform_post`, not a state.

### 4.3 Job

```mermaid
stateDiagram-v2
    [*] --> QUEUED
    QUEUED --> RUNNING
    RUNNING --> WAITING_BUDGET: reservation denied
    WAITING_BUDGET --> RUNNING: budget raised by owner
    RUNNING --> WAITING_PROVIDER: async provider job submitted
    WAITING_PROVIDER --> RUNNING: poll complete
    RUNNING --> NEEDS_REVIEW: non-idempotent call outcome uncertain
    NEEDS_REVIEW --> RUNNING: owner resolves
    RUNNING --> SUCCEEDED
    RUNNING --> FAILED: non-retryable error or attempts exhausted
    QUEUED --> CANCELED
    RUNNING --> CANCEL_REQUESTED
    WAITING_BUDGET --> CANCELED
    WAITING_PROVIDER --> CANCEL_REQUESTED
    CANCEL_REQUESTED --> CANCELED: current step finished or safely aborted; reservations released
    SUCCEEDED --> [*]
    FAILED --> [*]
    CANCELED --> [*]
```

## 5. Invariants (each becomes a property-based test)

1. No `publication_attempt` in `UPLOADING`/`PUBLISHED*` exists without a matching unrevoked approval (hash, account, metadata, visibility, window).
2. Sum of `held + settled` reservations for a budget period never exceeds `cap` (under concurrency).
3. Every `claim` with importance ≥ high in an approved script has ≥1 `claim_support` whose `quoted_span` occurs in the snapshot text.
4. Every asset used in an approved render has a `rights_record` whose `permitted_destinations` include the approval's platform.
5. Assets, renders, approvals, snapshots and audit events are never updated or deleted (except `approval.revoked_at`).
6. Each transition has exactly one `audit_event`.
7. A render with `is_simulated = true` can never be approved for `public` visibility.
