# ADR-0007: Diagram- and footage-first visual strategy; AI video capped

- **Status:** Proposed (business + technical) · 2026-12-19
- **Context:** Fully AI-generated video costs ≈ USD 205–450/month at the target cadence vs a ≈ USD 45 usable budget, and AI-generated mechanical cutaways are often technically wrong — undermining the channel's value and inviting "inauthentic content" classification on YouTube.
- **Decision:** Each storyboard scene has a `shot_type`, chosen by rules:
  - Mechanism, process, quantity, comparison ⇒ **diagram** (Manim / SVG, labeled, code-reviewed) — default.
  - Real-world object or place ⇒ **licensed footage/photo** (public domain, CC with attribution, manufacturer press kits with explicit terms) recorded in `rights_record`.
  - Mood, transition, abstract concept ⇒ **AI still** with motion (Ken Burns / parallax), never labeled as a technical depiction.
  - At most a configurable number of **AI video** seconds per video (default 24 s per master and 6 s per short, with shorts reusing master clips where possible; weekly cap 30 s of new generation), for hero moments.
  The storyboard planner proposes; deterministic validation enforces the caps and the "mechanism ⇒ diagram/footage" rule (with owner override + reason).
- **Consequences:** + Accurate, cheaper, more original, reusable diagram library compounding over time. − Diagram templates need up-front investment (≈ 3–5 days for a starter library: arrows, flows, rotating parts, labeled cross-sections, charts).
