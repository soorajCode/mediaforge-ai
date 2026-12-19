# ADR-0001: Modular monolith with two processes

- **Status:** Proposed · 2026-12-19
- **Context:** One owner, one laptop, ~4 media items/week. BR §8 forbids premature microservices but requires API-first, testable modules and a growth path.
- **Decision:** A single Python package with domain modules (`catalog`, `discovery`, `editorial`, `media`, `render`, `review`, `distribution`, `analytics`, `finance`, `workflow`) and two entry points from the same code: `api` (FastAPI) and `worker` (job runner). Module boundaries are enforced by `import-linter` contracts in CI. The React Studio is a separate front-end package that only talks to `/api/v1`.
- **Consequences:** + One deploy unit, one database, simple debugging, cheap. + Render workers can later be split out by running more `worker` processes with a capability filter, without changing code. − Boundary discipline relies on lint rules, not network separation.
- **Alternatives rejected:** Microservices (operational cost, no scaling need); single process with background threads (a long render would block or crash the API).
