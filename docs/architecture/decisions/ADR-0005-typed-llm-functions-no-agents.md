# ADR-0005: Five typed LLM functions; no agent framework

- **Status:** Proposed · 2026-12-19
- **Context:** BR §7 lists twelve logical roles but explicitly does not require twelve agents, and prefers deterministic services.
- **Decision:** LLMs are used only in five functions, each with a Pydantic input/output schema, a versioned prompt template, a token/cost cap, and an offline evaluation set:
  1. `propose_angles(topic, existing_catalog) -> [Angle]`
  2. `draft_script(topic, angle, sources, profile) -> Script` (claims inline with source IDs)
  3. `verify_claims(script, snapshots) -> [ClaimVerdict]` (followed by deterministic span/number checks)
  4. `plan_storyboard(script, profile, destinations) -> Storyboard + [ShortPlan]`
  5. `write_destination_copy(variant, capability_profile) -> Copy` (followed by deterministic validators)
  None of these functions have tools that mutate state. Calls run as job steps, so they are budgeted, cached and retried like any other provider call. Model choice per function is configuration (e.g. cheap model for #1 and #5, stronger model for #2 and #3).
- **Consequences:** + Predictable cost, unit-testable with recorded responses, easy to swap models. − Less "autonomy"; deliberately so.
- **Alternatives rejected:** CrewAI/LangGraph/AutoGen multi-agent orchestration (no measured benefit, harder to bound cost and test).
