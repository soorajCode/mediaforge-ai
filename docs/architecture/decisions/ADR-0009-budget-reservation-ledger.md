# ADR-0009: Atomic budget reservations in the database ledger

- **Status:** Proposed · 2026-12-19
- **Context:** BR §6 requires atomic reservation before external generation, settlement, conservative bounds, hard caps, per-scene/video/channel caps and kill switches, including under concurrent requests (BR Inc. 3).
- **Decision:** `finance.reserve(scope_chain, amount_upper, step_id)` runs in a `BEGIN IMMEDIATE` transaction: checks kill switches, then for each applicable budget (global → brand → project → scene) that `settled + held + amount_upper ≤ cap`, then inserts `held` reservations. `settle(actual)` replaces the hold with a `cost_event` (if actual > hold, record the overage and trip a warning; never silently exceed the cap on subsequent calls). `release()` on failure without charge. Provider invoices are imported monthly for reconciliation. Amounts are integer minor units with explicit currency and FX rate; INR is the reporting currency.
- **Consequences:** + Correct under concurrency on SQLite (writes serialize) and Postgres (`SELECT ... FOR UPDATE` on budget rows). − Conservative upper bounds may block borderline calls; owner can raise caps explicitly.
