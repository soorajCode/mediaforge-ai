# ADR-0014: Content-addressed asset store behind an interface

- **Status:** Proposed · 2026-12-19
- **Context:** BR requires immutable versioned assets with hashes and provenance, local filesystem first, object storage later, and protection of local paths/URLs.
- **Decision:** `AssetStore` interface with `put(bytes|path) -> sha256`, `open(sha256)`, `signed_url(sha256, ttl)`. Local implementation stores files at `assets/ab/cd/<sha256>` (write to temp, fsync, atomic rename), read-only after write. Clients never see filesystem paths; downloads go through `/api/v1/assets/{id}/download` with short-lived HMAC-signed tokens. Garbage collection only removes blobs unreferenced by any asset row and older than a retention window. S3-compatible implementation added at Stage 2.
- **Consequences:** + Dedup for free (cache hits), integrity checks trivial, path traversal impossible by construction. − Human-browsing the folder needs the Studio or a CLI (`mediaforge assets show`).
