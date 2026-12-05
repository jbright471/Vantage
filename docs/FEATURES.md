# Features

The full list. [The README](../README.md) covers what Vantage is for; this is
what it currently does, grouped by surface.

Everything here is implemented and tested. Planned work lives in
[ROADMAP.md](../ROADMAP.md).

## Fleet health

- Live node health for local and remote machines
- GPU telemetry from remote Linux workers
- Heartbeat freshness meters with visual decay
- Attention ribbon and warning strip for stale, degraded, and drift states
- Node diagnostics with observed errors and suggested remediation
- Deployment health endpoints for liveness and readiness checks
- SSE-based live UI updates

## Operator actions

- Verified node refresh remediation with durable action results
- Node quarantine and re-enable actions with strict confirmation
- Local Ollama endpoint disable actions for known-bad endpoints, applied across
  polling, capability checks, and eval execution
- Warning acknowledgement with durable audit records
- Eval schedule health warnings for failed auto-executed prompt suites
- Local LLM capability checks from the Models surface

## Models and routing

- Merged model inventory across nodes
- Model placement details with Ollama digests
- Operator-editable routing policy lanes with model-specific rules, dry-run
  simulation, failover flags, route history, and strict override confirmation

## Eval Lab

- One-click starter smoke suite
- Executable prompt suites with richer score types, including guided guarded
  local-LLM judge configs
- Placement comparison and baseline regression checks
- Configurable intelligence windows and managed scope presets
- Trend summaries, flakiness detection, and failure clustering
- Manual local-LLM assisted summaries
- Recurring schedules with opt-in auto-execution
- Suite import/export and lifecycle cleanup

## Audit and history

- Remote run ingestion from node agents
- Backend-filtered run history with pagination
- CSV, JSON, and HMAC-signed bundle audit exports, plus a CLI verification
  helper that runs anywhere Python does

## Security

- Shared-token authentication for the operator console, exchanged for a signed,
  HttpOnly session cookie with double-submit CSRF protection
- Shared-token authentication for node agents, with optional HMAC request
  signing, nonce replay protection, and an action allowlist
- Per-IP login rate limiting and LLM concurrency and rate leases
- Security-event counters surfaced in the UI
- Non-root containers and hardened network defaults
- Automated dependency, container, secret, and static-analysis scanning, with
  SBOM generation on release

## Deployment

- Docker Compose development environment
- Production Compose profile with Alembic migrations and a persisted SQLite
  volume
- SQLite persistence with bounded snapshot pruning
- Optional non-SQLite SQLAlchemy URLs for Postgres-backed deployments
- Structured JSON backend logs for container and service supervisors
- Portainer deployment guide, setup checker, bounded Docker log rotation, and
  SQLite backup/restore guidance
- GitHub release bundle workflow with SHA256 checksums
- Generic systemd installer for remote Linux agents
- Optional local node-agent boundary for future host-level remediation

## Onboarding and integration

- Demo mode with synthetic nodes, runs, models, evals, warnings, and routing
  policies, safe to screenshot and share
- First-run onboarding checklist in the web UI
- First-run setup wizard for token, node registry, local Ollama, and
  verification snippets
- Product microsite and install walkthrough assets
- Integration API for n8n and scripts: event export, webhook and SMTP email
  dispatch, router-log import, scheduled Markdown reports, integration health,
  security-event counters, and collector discovery
