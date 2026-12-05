# Screenshot Guide

Use this guide when preparing README images, GitHub release media, or a public demo walkthrough.

## Recommended Demo Setup

Run Vantage with seeded synthetic data:

```bash
cp .env.example .env  # PowerShell: Copy-Item .env.example .env
python scripts/rotate_agent_token.py --env-file .env --apply
python scripts/rotate_control_plane_secrets.py --env-file .env --apply
(Get-Content .env) -replace '^VANTAGE_DEMO_MODE=.*', "VANTAGE_DEMO_MODE=1" | Set-Content .env
docker compose up --build -d
```

Leave background polling on. It used to have to be disabled for captures,
because the poll loop overwrote the seeded fleet with connection errors.
Demo mode now supplies its own telemetry, so the fleet stays healthy and the
numbers keep moving while you capture.

Copy the operator token to the clipboard without showing it in the recording, then sign in. This avoids exposing real node names, private IP addresses, model paths, local filesystem details, or credentials.

## Capturing

`dashboard-overview.png` and `operator-guide-drawer.png` are generated, not
hand-taken:

```powershell
cd frontend
$env:VANTAGE_CONTROL_PLANE_TOKEN = "<the demo instance token>"
npm run screenshots
```

It signs in, waits for a poll cycle to land, and writes 1264x720 PNGs into
`docs/screenshots/`. Before saving it reads the rendered page and refuses to
write if it finds a private-range address, a Windows user path, or a raw OS
error, so a capture taken against a real fleet by mistake fails instead of
being published. The rest of the list below is still manual.

## Capture List

- Dashboard overview with attention ribbon, telemetry strip, and onboarding checklist.
- Nodes surface showing both demo nodes healthy and live.
- Runs drawer showing full JSON metadata and complete Run ID.
- Models surface showing replicated model placement.
- Routing surface showing dry-run simulation and strict confirmation.
- Eval Lab with score history, visual filters, and assisted-summary controls.
- Operator Guide drawer open over live telemetry.

## Redaction Rules

- Do not publish screenshots containing real bearer tokens, `.env` values, local filesystem paths, or private IP addresses.
- Prefer `demo-control` and `demo-worker` for public captures.
- If real screenshots are unavoidable, blur base URLs, node names, model names that reveal private workflows, and any run metadata containing prompts.

## Image Naming

Store final public images under `docs/screenshots/` using lowercase descriptive names:

- `dashboard-overview.png`
- `setup-wizard.png`
- `nodes-diagnostics.png`
- `runs-drawer.png`
- `routing-simulation.png`
- `eval-intelligence.png`
- `operator-guide-drawer.png`
- `product-microsite.png`

## Current Public Captures

The repository stores public-safe captures under `docs/screenshots/`. Regenerate them from demo mode when the UI changes materially.
