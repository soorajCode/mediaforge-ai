# MediaForge AI

A local-first production engine for original, AI-assisted explainer content. One owner runs it on a
Mac. It exposes a versioned HTTP API (`/api/v1`) that the Studio web app, an independent mock client and
future mobile or third-party clients all use the same way.

**Status: Increment 1 (foundation, topic discovery and budget control).** It does not render
video, generate media or publish anything yet. See [what Increment 1 contains](#what-increment-1-contains)
and the [acceptance evidence](docs/acceptance/increment-1.md).

Architecture, decisions and the full plan are in [`docs/`](#documentation).

## Quick start

Requirements: macOS or Linux, Python 3.12+, [uv](https://docs.astral.sh/uv/), Node 22, `make`.

```bash
make setup        # uv sync + npm ci
make init         # migrate the database, create the owner, print an API token once
make demo-inc1    # optional: demo brand, 3 manual destination accounts, 25 topics, INR budgets
make dev          # API on 127.0.0.1:8000, worker, Studio on 127.0.0.1:5173
```

Open <http://127.0.0.1:5173> and paste the token that `make init` printed. On a Mac the token is also
stored in the Keychain (service `mediaforge`, account `owner_token`). Lost it? `uv run mediaforge token`
prints a new one.

Everything runs in **mock mode** by default: no account, no API key and no money is needed. The mock
LLM is deterministic and records simulated charges. Studio shows a "Mock mode" badge while it is on.

## Commands

| Command | What it does |
| --- | --- |
| `make help` | List all targets |
| `make setup` | Install Python and Studio dependencies |
| `make init` | Migrate, load platform capability profiles, create the owner and token |
| `make dev` | Start API, worker and Studio together (honcho, see `Procfile`) |
| `make api` / `make worker` / `make web` | Start one process |
| `make demo-inc1` | Seed the Increment 1 demo data and print the ranked backlog |
| `make test` | Whole automated suite: Python (pytest) and Studio (vitest) |
| `make test-postgres` | Same suite, also against PostgreSQL (set `MEDIAFORGE_TEST_POSTGRES_URL`) |
| `make lint` | ruff, formatting check, import-linter module rules |
| `make typecheck` | mypy strict (server and mock client) and `tsc` for Studio |
| `make check` | lint + typecheck + test, which is what CI runs |
| `make contract` | Regenerate the OpenAPI export, the product contract and Studio's client types |
| `make backup` | Online SQLite backup with integrity check into `var/backups/` |
| `make audit` | Dependency vulnerability audit (pip-audit, npm audit) |

The `mediaforge` CLI (`uv run mediaforge --help`) has `migrate`, `init`, `token`, `serve`, `worker`,
`demo-inc1`, `backup` and `export-openapi`.

## Example: the API without Studio

```bash
TOKEN=...   # from make init
curl -s http://127.0.0.1:8000/api/v1/health
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/v1/brands

# Every POST needs an Idempotency-Key. Same key + same body returns the original result
# (header Idempotent-Replayed: true); same key + different body returns 409.
curl -s -X POST http://127.0.0.1:8000/api/v1/brands/$BRAND/angle-jobs \
  -H "Authorization: Bearer $TOKEN" -H "Idempotency-Key: $(uuidgen)" \
  -H "Content-Type: application/json" -d '{"count": 5}'      # 202 + Job; poll GET /api/v1/jobs/{id}
```

Interactive docs: <http://127.0.0.1:8000/api/v1/docs>. The independent mock client in
[`clients/mock_client`](clients/mock_client/README.md) runs the whole Increment 1 flow over HTTP only:

```bash
PYTHONPATH=clients/mock_client/src uv run python -m mediaforge_mock_client \
  --base-url http://127.0.0.1:8000 --token "$TOKEN"
```

## What Increment 1 contains

- **Brands and destinations.** A brand profile with editorial settings and score weights; manual-mode
  destination accounts for YouTube, Instagram and Facebook linked to versioned platform capability
  profiles. Unverified platform facts are stored as null, not guessed.
- **Topic backlog.** Topics with evidence. Each piece of evidence has a source, a quality
  (`actual`, `estimated`, `manual`) and a value that may be null, meaning unknown. Unknown is never stored
  or shown as zero.
- **Explainable scoring.** A documented weighted formula
  (`total = Σ wᵢ·cᵢ / Σ wᵢ`, unknown components count as a neutral 50 and lower the *coverage*). Each
  score card keeps the weights it used. Overrides need a reason and are audited.
- **Duplicate detection.** Exact, near-exact (normalized title, token sort ratio ≥ 92) and semantic
  (embeddings) matching against every topic of the brand, including rejected and archived ones.
- **Angle proposals.** A background job asks the LLM for new angles through the paid-call protocol. In
  mock mode it is deterministic and free.
- **Signals.** A job fetches Wikipedia pageviews and YouTube competition when keys and network allow, and
  records explicit nulls with a note when they do not.
- **Budget ledger.** Monthly caps per scope (global and brand) in INR, reserve before a paid call, settle
  after it, a kill switch, and usage reporting. Concurrent reservations cannot exceed the cap.
- **Durable jobs.** A database-backed runner with leases, heartbeats, checkpoints, retries with
  backoff, cancel and resume. A paid call whose result is uncertain after a crash goes to `NEEDS_REVIEW`
  instead of being paid for twice.
- **Workflow and audit.** Topic, job and step state machines. Every status change goes through one
  service that writes exactly one audit event.
- **API.** Bearer-token owner auth, idempotency keys, RFC 9457 problem responses with stable codes,
  optimistic concurrency (`expected_version`), owner isolation on every object.
- **Studio.** Backlog with filters, topic detail with the score explanation, approve/reject/archive,
  override with reason, jobs with cancel and resume, budget and kill switch.

Not in Increment 1, by agreement: scripts, narration, visuals, rendering, exports, publishing,
analytics, mobile, the public API and real provider accounts.

## Configuration

Settings come from environment variables with the `MEDIAFORGE_` prefix (see
`src/mediaforge/platform/config.py`). The useful ones:

| Variable | Default | Meaning |
| --- | --- | --- |
| `MEDIAFORGE_MODE` | `mock` | `mock` never calls a paid provider; `live` uses the configured providers |
| `MEDIAFORGE_DATA_DIR` | `./var` | SQLite database, assets, backups |
| `MEDIAFORGE_DATABASE_URL` | SQLite in data dir | Or `postgresql+psycopg://…` |
| `MEDIAFORGE_HOST` / `MEDIAFORGE_PORT` | `127.0.0.1` / `8000` | The API refuses non-loopback hosts |
| `MEDIAFORGE_LLM_PROVIDER` | `mock` | `anthropic` or `openai_compatible` (e.g. a local server) in live mode |
| `MEDIAFORGE_LLM_MODEL` / `MEDIAFORGE_LLM_BASE_URL` | none | Model and endpoint for the chosen provider |
| `MEDIAFORGE_EMBEDDING_PROVIDER` | `lexical` | `fastembed` (needs `uv sync --extra embeddings`, downloads bge-small once) |
| `MEDIAFORGE_FX_USD_INR` / `MEDIAFORGE_FOREIGN_COST_OVERHEAD` | `92.1` / `1.20` | Conservative conversion of USD prices into INR (GST/FX buffer) |

Secrets are never put in the database, logs or files. They are read from the OS keychain (service
`mediaforge`) or, for CI and headless Linux, from `MEDIAFORGE_SECRET_<NAME>`:

```bash
uv run python -c "import keyring; keyring.set_password('mediaforge', 'anthropic_api_key', input('key: '))"
```

Names used: `anthropic_api_key`, `openai_compatible_api_key`, `youtube_data_api_key`.

## Costs and what "simulated" means

The working cap is the owner's INR 5,000/month (the demo seeds that as the global budget and INR 4,000 for
the brand). Before a paid step runs, the worker reserves its *conservative* estimate. If the reservation
would exceed any cap, or the kill switch is on, the step waits in `WAITING_BUDGET` and nothing is called.

In mock mode, charges are **simulated**: they go through the same reserve and settle path and **count
against the cap**, so budget behaviour can be tested, but no money moves. Studio and `GET /usage` show
them separately as `simulated_settled`. Provider prices live in `src/mediaforge/media/data/prices.yaml`
and must be checked before live use.

## Backup and restore

`make backup` takes an online SQLite backup, runs `PRAGMA integrity_check` on the copy and writes an
asset manifest. To restore: stop `make dev`, copy the backup file over `var/mediaforge.db` (remove any
`mediaforge.db-wal` and `-shm` files next to it), run `uv run mediaforge migrate`, then start again. See
[docs/operations/backup-restore.md](docs/operations/backup-restore.md).

## Security notes

- The API listens on loopback only and refuses any other bind address. Studio reaches it through
  Vite's proxy on the same loopback origin.
- Tokens are random 256-bit values stored as SHA-256 hashes. Studio keeps the token in
  `sessionStorage` for the current tab only.
- Logs are JSON and pass through a redaction filter (bearer tokens, API keys, `mf_` tokens).
- Every object is scoped to its owner. Another owner's object answers 404, not 403.

## Repository layout

```
src/mediaforge/     modular monolith: platform, identity, catalog, discovery, finance, jobs, workflow,
                    media (ports, adapters, registry), api, demo, cli
migrations/         Alembic migrations (SQLite and PostgreSQL)
web/                Studio (React, Vite, TanStack Query, client types generated from OpenAPI)
clients/mock_client independent HTTP client used for the end-to-end test
tests/              unit, integration, contract, property, e2e
docs/               architecture, ADRs, API contract, business docs, acceptance evidence
scripts/            contract sync
```

Module boundaries are enforced by import-linter (`make lint`) and by `tests/unit/test_architecture_rules.py`.

## Documentation

- [Architecture](docs/architecture/mediaforge-ai.md), [domain model](docs/architecture/domain-model.md),
  [local vs cloud AI](docs/architecture/local-vs-cloud.md), [decisions (ADRs)](docs/architecture/decisions/README.md)
- [API contract](docs/api/openapi.yaml) (implemented operations are kept identical to
  [the generated export](docs/api/openapi-v1-implemented.json) by a test)
- [Requirements review](docs/business/requirements-review.md), [cost model](docs/business/cost-model.md),
  [implementation plan](docs/business/implementation-plan.md)
- [Increment 1 acceptance evidence](docs/acceptance/increment-1.md)
