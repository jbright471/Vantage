# Operations

This guide covers running Vantage locally with Docker Compose and deploying the lightweight remote agent to Linux worker nodes.

The examples below use `control-plane` as an example control-plane node name and `remote-worker` as an example remote worker node name. Replace them with names from your own homelab.

## Local Development

Requirements:

- Docker Desktop with WSL2 enabled on Windows
- Git
- Existing local Ollama-compatible endpoints if you want live model inventory. The default is Ollama's own `http://127.0.0.1:11434`; set `VANTAGE_LOCAL_OLLAMA_BASE_URLS` if a router fronts your endpoints on another port, such as `http://127.0.0.1:11400`.
- On each remote Linux worker: `python3` **and** its virtual-environment package. Debian, Ubuntu and Mint ship these separately, so a stock install has `python3` but cannot create a virtual environment. Run `sudo apt install python3-venv` before `deploy/agent/install.sh`.

Create a local secret file with independent agent, operator, and session secrets:

```bash
cp .env.example .env  # PowerShell: Copy-Item .env.example .env
python scripts/rotate_agent_token.py --env-file .env --apply
python scripts/rotate_control_plane_secrets.py --env-file .env --apply --include-audit-signing-key
```

Start the stack:

```powershell
docker compose up --build -d
```

Open:

- UI: [http://127.0.0.1:5173](http://127.0.0.1:5173)
- API: [http://127.0.0.1:8000](http://127.0.0.1:8000)

Watch logs:

```powershell
docker compose logs -f
```

Check health:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health/live
Invoke-RestMethod http://127.0.0.1:8000/api/health/ready
```

Stop:

```powershell
docker compose down
```

## Production Direction

The current `docker-compose.yml` is development-oriented. It mounts local source directories into containers so FastAPI reload and Vite HMR stay fast.

Use [docker-compose.prod.yml](../docker-compose.prod.yml) for a production-style deployment through Portainer or another Compose host. It builds immutable backend and frontend images, persists SQLite to a named volume, runs Alembic migrations before the backend starts, serves the frontend through Nginx, and wires container health checks.

Production Compose publishes only the frontend on `VANTAGE_BIND_ADDRESS` (default `127.0.0.1`). The backend is reachable only through the internal Compose network and the frontend `/api` proxy. For trusted remote access, bind to a specific LAN/VPN interface and enforce host firewall rules; use `0.0.0.0` only when the host network policy already limits access.

Before starting production Compose, create an ignored environment file and generate all required secrets:

```bash
cp .env.production.example .env.production  # PowerShell: Copy-Item .env.production.example .env.production
python scripts/rotate_agent_token.py --env-file .env.production --apply
python scripts/rotate_control_plane_secrets.py --env-file .env.production --apply --include-audit-signing-key
docker compose -f docker-compose.prod.yml --env-file .env.production up --build -d
```

The audit-signing option enables signed bundles during initial setup. Preserve that generated key so older bundles remain verifiable; omit the option during routine operator/session credential rotation unless you intentionally want to rotate the audit trust root.

If you keep production values in a file, copy [.env.production.example](../.env.production.example) to `.env.production`, fill in real values, and run:

```powershell
docker compose -f docker-compose.prod.yml --env-file .env.production up --build -d
```

`.env.production` is ignored by git. Keep real tokens out of Compose YAML, screenshots, tickets, and docs.

Production posture:

- do not mount source code into containers
- persist `vantage.sqlite3` to the `vantage_data` volume or configure `VANTAGE_DATABASE_URL` for an external Postgres database
- provide `VANTAGE_AGENT_SHARED_TOKEN` as a secret or environment variable, not in the Compose file
- provide independent `VANTAGE_CONTROL_PLANE_TOKEN` and `VANTAGE_SESSION_SIGNING_KEY` values
- set `VANTAGE_SESSION_COOKIE_SECURE=1` whenever the browser reaches Vantage over HTTPS
- retain the default LLM/eval rate, concurrency, output-token, and response-size bounds unless capacity testing justifies a change
- use `VANTAGE_AGENT_AUTH_MODE=hmac` when request signing and replay protection are required
- provide `VANTAGE_AUDIT_SIGNING_KEY` when signed run-history bundles are part of your audit process
- set `VANTAGE_EXTERNAL_API_TOKEN` before exposing integration endpoints to n8n, scripts, or other automation
- keep `VANTAGE_DEMO_MODE=0` unless intentionally running a public demo or screenshot instance
- keep `VANTAGE_BIND_ADDRESS=127.0.0.1`, or select a specific trusted LAN/VPN interface
- keep the backend on the internal Compose network and use the frontend `/api` proxy
- use `/api/health/ready` as the backend deployment gate

## Run One Backend Worker

The backend is built to run as a single process, and the shipped image starts
it that way. Several limits are held in process memory with no shared store
behind them, so running more than one worker silently multiplies them instead
of distributing them:

| What | Where it lives | What N workers does |
| --- | --- | --- |
| Login failure count per client address | `backend/app/security/control_plane.py` | A client gets N times the failed logins before being blocked |
| LLM requests per minute (`VANTAGE_LLM_REQUESTS_PER_MINUTE`) | `backend/app/security/resource_limits.py` | N times the configured rate reaches your models |
| LLM concurrency lease (`VANTAGE_LLM_MAX_CONCURRENCY`) | `backend/app/security/resource_limits.py` | N times the configured concurrency |

Nothing fails loudly when this happens — the limits simply stop meaning what
the setting says, which is the kind of quiet divergence Vantage exists to make
visible. Do not add `--workers` or a process manager in front of the backend,
and do not scale the `backend` service to more than one replica.

The remote agent's nonce replay cache (`agent/app/auth.py`) has the same
property on each worker host. One agent process per node is the supported
layout.

Horizontal scaling would need these moved to a shared store. That is not in v1,
and for a single operator watching a handful of machines it is not the
bottleneck — the poll loop and SQLite are.

## Portainer Deployment Sketch

See [PORTAINER.md](./PORTAINER.md) for the full deployment guide.

Short version:

1. Push the Vantage repository, release bundle, or built images to a location your Portainer host can reach.
2. Create a Portainer stack from `docker-compose.prod.yml`.
3. Set `VANTAGE_AGENT_SHARED_TOKEN` in Portainer environment variables or secrets.
4. Mount persistent storage for SQLite, or configure an external Postgres URL.
5. Start the stack and confirm:

```powershell
Invoke-RestMethod http://<host>:5173/api/health/live
Invoke-RestMethod http://<host>:5173/api/health/ready
```

6. Open the UI at:

```text
http://<host>:5173
```

## Setup Checks

Use [scripts/check_setup.py](../scripts/check_setup.py) to validate the local deployment surface before trusting a stack:

```powershell
python scripts/check_setup.py --env-file .env.production --compose-file docker-compose.prod.yml --remote-agent-url http://<remote-agent-ip>:9110 --control-plane-url http://<control-plane-host>:5173
```

The check covers Docker availability, Compose configuration, token presence, auth mode, optional audit signing key, bootstrap config presence, optional SQLite path parent directory, backend readiness, and remote-agent reachability.

SQLite remains the default database. If you set `VANTAGE_DATABASE_URL=postgresql+psycopg://...`, use your Postgres backup and monitoring workflow and remember that Postgres alone does not make multiple active control planes safe.

## Integrations And Automation

Vantage exposes local-first integration endpoints under `/api/integrations/*`. They are intended for n8n, cron scripts, local webhook receivers, and incident-note exports.

Recommended production environment:

```text
VANTAGE_EXTERNAL_API_TOKEN=<generated-token>
VANTAGE_WEBHOOK_URL=http://<automation-host>:<port>/<path>
VANTAGE_WEBHOOK_ALLOWED_HOSTS=<automation-host>:<port>
VANTAGE_WEBHOOK_ALLOW_PRIVATE_NETWORKS=1
VANTAGE_EMAIL_SMTP_HOST=<smtp-host>
VANTAGE_EMAIL_SMTP_PORT=587
VANTAGE_EMAIL_SMTP_USERNAME=<smtp-user>
VANTAGE_EMAIL_SMTP_PASSWORD=<smtp-password>
VANTAGE_EMAIL_FROM=vantage@<your-domain>
VANTAGE_EMAIL_TO=operator@<your-domain>
VANTAGE_EMAIL_USE_TLS=1
```

Common checks:

```powershell
Invoke-RestMethod http://<control-plane-host>:5173/api/integrations/events `
  -Headers @{ "X-Vantage-Api-Key" = "<external-api-token>" }

Invoke-RestMethod http://<control-plane-host>:5173/api/integrations/reports/operator.md `
  -Headers @{ "X-Vantage-Api-Key" = "<external-api-token>" }
```

Use [docs/integrations/N8N_EXAMPLES.md](./integrations/N8N_EXAMPLES.md) for scheduled pulls, webhook dispatch, router-log import, and Markdown report export examples.

If you do not use n8n or cron, enable the built-in report worker:

```text
VANTAGE_REPORT_SCHEDULE_ENABLED=1
VANTAGE_REPORT_OUTPUT_DIR=/data/reports
```

The worker writes Markdown reports on the cadence set by `report_schedule_interval_seconds`.

Check integration health from the UI panel or API:

```powershell
Invoke-RestMethod http://<control-plane-host>:5173/api/integrations/health
```

## Token Rotation

Generate a replacement agent token without changing files:

```powershell
python scripts/rotate_agent_token.py
```

Apply a new token to `.env.production`:

```powershell
python scripts/rotate_agent_token.py --env-file .env.production --apply
```

Then copy the same value into each protected remote agent env file, restart the backend, restart every `vantage-agent` service, and verify node health. If you use `VANTAGE_AGENT_AUTH_MODE=bearer_or_hmac` during migration, return to `hmac` once all nodes are aligned.

## Remote Linux Agent

The remote agent is a FastAPI service managed by systemd.

Generic service file path:

```text
deploy/agent/vantage-agent.service
```

Default port:

```text
9110
```

### Install On A Worker Node

Copy the repository, release bundle, or `agent/` plus `deploy/agent/` files onto the worker node. From the repository root on the worker:

```bash
sudo VANTAGE_AGENT_NODE_ID="<your-node-id>" \
  VANTAGE_AGENT_AUTH_MODE="hmac" \
  VANTAGE_AGENT_KEY_ID="vantage-lan-v1" \
  VANTAGE_AGENT_OLLAMA_BASE_URLS="http://127.0.0.1:11434" \
  VANTAGE_AGENT_CONTROL_PLANE_CIDRS="<control-plane-ip>/32" \
  bash deploy/agent/install.sh
```

The installer prompts for the shared agent secret on an interactive terminal and does not place it in shell history. Use the same value stored as `VANTAGE_AGENT_SHARED_TOKEN` on the control plane.

The installer creates:

- `/opt/vantage/agent`
- `/opt/vantage/.venv`
- `/opt/vantage/vantage-agent.env`
- `/etc/systemd/system/vantage-agent.service`
- `/etc/systemd/system/vantage-agent.service.d/network-policy.conf` when control-plane CIDRs are supplied

Set `VANTAGE_AGENT_NODE_ID` to the same node ID used in `config/vantage.bootstrap.toml`. If you need a custom install path, set `VANTAGE_INSTALL_DIR`. If you need a custom service user, set `VANTAGE_AGENT_USER`.

The systemd service listens on TCP `9110` so the registered control plane can reach it. `VANTAGE_AGENT_CONTROL_PLANE_CIDRS` applies a service-local deny-by-default IP policy while preserving loopback access to Ollama. Retain a worker firewall or trusted VPN as defense in depth. HMAC authenticates and integrity-protects requests but does not encrypt prompts, responses, or telemetry; use a trusted LAN, VPN, or TLS tunnel and never publish the agent port to the internet.

Check status:

```bash
systemctl status vantage-agent --no-pager
```

## Agent Verification

Unauthenticated requests should fail:

```powershell
Invoke-WebRequest http://<remote-agent-ip>:9110/health -SkipHttpErrorCheck
```

Run the authenticated health check from the control-plane checkout. The checker generates an HMAC timestamp, nonce, body digest, and signature without printing the token:

```powershell
python scripts/check_setup.py --env-file .env --remote-agent-url http://<remote-agent-ip>:9110
```

The control plane should show the node as healthy:

```powershell
Invoke-RestMethod http://<control-plane-host>:5173/api/nodes
```

## Health Checks And Logs

The control-plane backend exposes three health endpoints:

| Endpoint | Purpose | Dependency Level |
| --- | --- | --- |
| `/api/health` | Backward-compatible basic status check. | Process only |
| `/api/health/live` | Liveness check for container or service supervisors. | Process only |
| `/api/health/ready` | Readiness check before trusting the UI or routing traffic. | Database, required tables, bootstrap config |

Use `/api/health/live` for restart decisions. Use `/api/health/ready` for deployment verification and load-gate checks. A readiness failure returns HTTP `503` and identifies the failed check without exposing secrets, local filesystem paths, or private network configuration.

For public demos, set `VANTAGE_DEMO_MODE=1`. Leave polling on: demo mode swaps the observation, not the pipeline, so the console stays live and the freshness states stay truthful. Freezing it would let the seeded snapshot age into `STALE` on camera. The setup checker warns if demo mode is enabled during production verification.

Backend logs are emitted as JSON to stdout so Docker, Portainer, systemd, or a future log collector can ingest them consistently. Each record includes a timestamp, log level, logger name, message, and exception details when present.

Production Compose rotates Docker JSON logs using:

```yaml
max-size: "10m"
max-file: "5"
```

For Portainer, inspect container logs during deployment and configure host-level Docker log retention if you override the Compose logging options.

For systemd-managed agents, read logs with:

```bash
journalctl -u vantage-agent -f
```

The service uses `SyslogIdentifier=vantage-agent` so entries are easy to filter. Journald retention is controlled by the host's `/etc/systemd/journald.conf`, commonly through `SystemMaxUse`, `RuntimeMaxUse`, and `MaxRetentionSec`.

## Database Protection

Snapshot pruning is automatic during the backend polling loop.

Current defaults:

- keep snapshots for `24` hours
- keep at most `5000` snapshots per node
- keep at least `1` snapshot per node

Tune these in [config/vantage.bootstrap.toml](../config/vantage.bootstrap.toml).

## Database Backup And Restore

SQLite backups should use the SQLite backup API instead of copying the database file while the backend may be writing.

Create a backup from the host path or extracted volume file:

```bash
mkdir -p backups
source_db="vantage.sqlite3"
target_db="backups/vantage-$(date +%Y%m%d-%H%M%S).sqlite3"
python -c "import sqlite3, sys; src=sqlite3.connect(sys.argv[1]); dst=sqlite3.connect(sys.argv[2]); src.backup(dst); src.close(); dst.close()" "$source_db" "$target_db"
```

```powershell
New-Item -ItemType Directory -Force backups | Out-Null
$source = "vantage.sqlite3"
$target = "backups/vantage-$(Get-Date -Format yyyyMMdd-HHmmss).sqlite3"
python -c "import sqlite3, sys; src=sqlite3.connect(sys.argv[1]); dst=sqlite3.connect(sys.argv[2]); src.backup(dst); src.close(); dst.close()" $source $target
```

Restore only while the backend is stopped:

```powershell
docker compose -f docker-compose.prod.yml stop backend
Copy-Item backups/<backup-file>.sqlite3 <database-path-or-mounted-volume-file> -Force
docker compose -f docker-compose.prod.yml start backend
Invoke-RestMethod http://<host>:5173/api/health/ready
```

For always-on deployments, evaluate Litestream or another WAL-aware backup tool once Vantage is running continuously.

## Alembic Migrations

Production images run `python -m alembic upgrade head` before starting the backend.

For a new database, migrations create the schema before FastAPI starts. For an existing pre-Alembic database, take a SQLite backup first, then stamp the current schema:

```powershell
python -m alembic stamp head
```

When changing SQLAlchemy models:

```powershell
python -m alembic revision --autogenerate -m "describe schema change"
python -m alembic upgrade head
python -m pytest tests/backend -q
```

Always review generated migrations before committing them. SQLite table rewrites should use Alembic batch mode, which is enabled in `migrations/env.py`.

## Optional Local Node Agent

See [LOCAL_NODE_AGENT.md](./LOCAL_NODE_AGENT.md).

The short rule: do not make the Docker backend privileged just to restart host services or collect low-level hardware data. If Vantage needs host-level remediation on the control-plane machine, install a local systemd-managed agent and expose only narrow, allowlisted actions through authenticated HTTP.

## Operator Install From Bundle

1. Extract the release zip on the deployment host.
2. Copy `.env.production.example` to `.env.production`.
3. Run `python scripts/rotate_agent_token.py --env-file .env.production --apply`.
4. Run `python scripts/rotate_control_plane_secrets.py --env-file .env.production --apply --include-audit-signing-key`.
5. Preserve the generated `VANTAGE_AUDIT_SIGNING_KEY` so previously exported bundles remain verifiable.
6. Optionally generate and set `VANTAGE_EXTERNAL_API_TOKEN` before connecting n8n or scripts.
7. Edit `config/vantage.bootstrap.toml`.
8. Run `python scripts/check_setup.py --env-file .env.production`.
9. Start:

```powershell
docker compose -f docker-compose.prod.yml --env-file .env.production up --build -d
```

10. Verify through the published frontend:

```powershell
Invoke-RestMethod http://<control-plane-host>:5173/api/health/ready
```

## Public Demo From Source

For a public-safe demo instance:

```powershell
Copy-Item .env.example .env
Add-Content .env "VANTAGE_DEMO_MODE=1"
python scripts/rotate_agent_token.py --env-file .env --apply
python scripts/rotate_control_plane_secrets.py --env-file .env --apply --include-audit-signing-key
docker compose up --build -d
```

This keeps screenshots and walkthroughs on synthetic state instead of real homelab telemetry.

## Release Artifacts

How a release is cut, tagged and published is a maintainer process and lives in the repository at [RELEASE.md](./RELEASE.md); it is not part of the release bundle, because nothing in it is needed to run Vantage.

Build a local release bundle:

```powershell
python scripts/build_release.py --version v1.0.0
```

The bundle is written to `dist/releases/` with a matching `SHA256SUMS.txt`. GitHub Actions also builds and uploads the same artifacts when a `v*` tag is pushed.

Verify a signed audit bundle:

```powershell
$env:VANTAGE_AUDIT_SIGNING_KEY = "<same-secret-used-to-sign>"
python scripts/verify-audit-bundle.py <path-to-bundle.json>
```
