# ADR-0010: Version-bound approvals and the publication invariant

- **Status:** Proposed · 2026-12-19
- **Context:** BR §3.6/§4.2: approvals are bound to exact artifact version, destination account, metadata and window; no public posting without approval even under retries and failures.
- **Decision:** `approval` rows are immutable and store `render_sha256`, `destination_account_id`, `metadata_sha256` (canonical JSON of title/description/tags/disclosures/thumbnail hash), `visibility` and window. Publishing requires the invariant in architecture §6, checked in the same transaction that creates the attempt, plus a unique partial index preventing two live attempts per (approval, destination). Connectors re-verify the authorized remote account ID and set visibility from the approval only. Uncertain outcomes go to `UNKNOWN_REMOTE_STATUS`, which has no transition back to `UPLOADING`. Default visibility for API uploads is `private`.
- **Consequences:** + Unauthorized public posting is structurally impossible, and testable by property tests that randomize failures. − Any metadata tweak requires re-approval (intended).
