# Contributing

Vantage is early-stage, but it already has a few rules that keep the project coherent.

## Local Setup

Install dependencies:

```powershell
python -m pip install -e ".[dev]"
cd frontend
npm install
```

Run the Docker development stack:

```bash
cd ./vantage
cp .env.example .env  # PowerShell: Copy-Item .env.example .env
python scripts/rotate_agent_token.py --env-file .env --apply
python scripts/rotate_control_plane_secrets.py --env-file .env --apply
docker compose up --build -d
```

Run tests:

```powershell
python -m pytest tests -q
cd frontend
npm run build
```

Check which lines the backend tests actually reach:

```powershell
python -m pytest tests -q --cov=backend.app --cov-report=term-missing
```

Try the public-safe demo flow:

```powershell
(Get-Content .env) -replace '^VANTAGE_DEMO_MODE=.*', "VANTAGE_DEMO_MODE=1" | Set-Content .env
docker compose up --build -d
```

## Core Engineering Rules

- Preserve the separation between configured state, observed state, and derived display state.
- Passive polling belongs in `NodeSnapshot`.
- Meaningful actions, inferences, remote events, and scheduler work belong in `Run`.
- Do not make the frontend invent operational truth that is not present in backend state.
- Keep remote agent responses strict and Pydantic-validated.
- Keep secrets out of git.
- Keep public examples generic. Use `demo-control`, `demo-worker`, `<remote-agent-ip>`, and `./vantage` style placeholders instead of real homelab details.

## Backend Changes

Use the existing FastAPI and SQLAlchemy structure:

- API routes live under `backend/app/api/`
- collectors live under `backend/app/collectors/`
- operational logic lives under `backend/app/services/`
- SQLAlchemy tables live in `backend/app/models.py`

When changing persistence behavior, add focused tests under `tests/backend/`.

Schema changes must include an Alembic migration under `migrations/versions/`. Generate the draft, review it, and run it against a disposable SQLite database before committing:

```powershell
python -m alembic revision --autogenerate -m "describe schema change"
python -m alembic upgrade head
```

When changing polling, state derivation, or pruning, verify:

```powershell
python -m pytest tests/backend -q
```

## Agent Contract Changes

Agent routes live in [agent/app/main.py](./agent/app/main.py).

Pydantic contracts live in [agent/app/schemas.py](./agent/app/schemas.py).

Any contract change must update:

- `agent/app/schemas.py`
- `backend/app/collectors/remote.py`
- relevant tests under `tests/agent/` and `tests/backend/`
- [AGENT_CONTRACT.md](./docs/AGENT_CONTRACT.md)

Backward compatibility matters because remote agents may be deployed independently from the control plane.

## Frontend Changes

The UI is an operator tool, not a landing page. Prioritize:

- dense but readable information
- stable dimensions
- clear freshness and status labels
- predictable controls
- no invented state

Feature code lives under:

- `frontend/src/features/nodes/`
- `frontend/src/features/runs/`
- `frontend/src/features/models/`
- `frontend/src/features/routing/`

Shared API types and fetch helpers live in:

```text
frontend/src/api/client.ts
```

Run targeted UI tests and a build:

```powershell
cd frontend
npm run test -- --run
npm run build
```

## Deployment And Release Changes

Production packaging files include:

- [docker-compose.prod.yml](./docker-compose.prod.yml)
- [Dockerfile.backend.prod](./Dockerfile.backend.prod)
- [frontend/Dockerfile.prod](./frontend/Dockerfile.prod)
- [frontend/nginx.conf](./frontend/nginx.conf)
- [scripts/check_setup.py](./scripts/check_setup.py)
- [scripts/build_release.py](./scripts/build_release.py)
- [deploy/agent/](./deploy/agent)
- [.github/workflows/release.yml](.github/workflows/release.yml)
- [.github/workflows/security.yml](.github/workflows/security.yml)

When changing deployment behavior, update [OPERATIONS.md](./docs/OPERATIONS.md), [PORTAINER.md](./docs/PORTAINER.md), [RELEASE.md](./docs/RELEASE.md), and [SECURITY.md](./SECURITY.md) as needed.

Verify production packaging:

```powershell
$env:VANTAGE_AGENT_SHARED_TOKEN = "dev-check-agent-token-000000000000000000"
$env:VANTAGE_CONTROL_PLANE_TOKEN = "dev-check-control-token-000000000000000"
$env:VANTAGE_SESSION_SIGNING_KEY = "dev-check-session-key-00000000000000000"
docker compose -f docker-compose.prod.yml config --quiet
python scripts/check_setup.py --compose-file docker-compose.prod.yml
python scripts/build_release.py --version dev-check
Remove-Item Env:VANTAGE_AGENT_SHARED_TOKEN, Env:VANTAGE_CONTROL_PLANE_TOKEN, Env:VANTAGE_SESSION_SIGNING_KEY
```

## Pull Request Checklist

- Tests pass.
- Frontend build passes when UI code changes.
- Docs are updated when contracts, deployment, or security behavior changes.
- The in-app Operator Guide remains current when operator workflows change.
- New actions create auditable `Run` records.
- New node observations preserve freshness and last-known-state semantics.
- Secrets are not committed.
- Authentication and resource-limit changes include negative-path tests.
- The security workflow remains SHA-pinned and passes before merge.
- Demo mode still works when public-facing UI or docs change.

Use the repository pull request template and issue templates when working through GitHub. They are intentionally strict about operator safety and private-network redaction.

## Commit Style

Use short conventional-style messages when practical:

```text
feat: add remote run ingestion
fix: preserve stale node telemetry
docs: add agent contract
chore: update compose defaults
```
