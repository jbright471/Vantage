# Vantage

**One console for the machines running your local models.** Vantage watches your
Ollama hosts and tells you what is actually true right now — which nodes are up,
which models are really on them, what changed, and what you did about it. It
never takes them over.

![The Vantage dashboard showing a healthy two-node fleet](./docs/screenshots/dashboard-overview.png)

## Quick start

Demo mode seeds a synthetic fleet, so you can see the whole console before
pointing it at anything real.

```bash
cp .env.example .env
printf 'VANTAGE_DEMO_MODE=1\nVANTAGE_CONTROL_PLANE_TOKEN=%s\nVANTAGE_SESSION_SIGNING_KEY=%s\n' "$(python -c 'import secrets; print(secrets.token_urlsafe(36))')" "$(python -c 'import secrets; print(secrets.token_urlsafe(36))')" >> .env
docker compose up --build -d
```

Open <http://127.0.0.1:5173> and sign in with the `VANTAGE_CONTROL_PLANE_TOKEN`
value from your `.env`.

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
"VANTAGE_DEMO_MODE=1", "VANTAGE_CONTROL_PLANE_TOKEN=$(python -c 'import secrets; print(secrets.token_urlsafe(36))')", "VANTAGE_SESSION_SIGNING_KEY=$(python -c 'import secrets; print(secrets.token_urlsafe(36))')" | Add-Content .env
docker compose up --build -d
```

To connect real machines, set `VANTAGE_DEMO_MODE=0` and follow
[GETTING_STARTED.md](./docs/GETTING_STARTED.md). Vantage does not scan your network:
you install a small agent on each Linux model host and register it by URL.

## What Vantage is not

Knowing what a tool refuses to do is usually faster than reading its feature
list.

- **Not a gateway or proxy.** Vantage is never in the request path. Your
  inference traffic does not pass through it, and nothing stops working when it
  is down. If you want a routing proxy, you want LiteLLM.
- **Not an orchestrator.** It will not schedule jobs, place models, start or
  stop runtimes, or own your cluster. If you want that, you want GPUStack or
  KubeAI.
- **Not application tracing.** It watches the machines and the models, not the
  prompts and spans inside your app. If you want that, you want Langfuse or
  Phoenix.
- **Not multi-tenant.** It assumes one operator with one shared token. There are
  no users, roles, or org boundaries.
- **Not an autodiscovery tool.** Nothing appears by magic. You register each
  node deliberately, which is the point.

## What it does

- **Live fleet health** for local and remote machines — GPU, CPU, memory and
  Ollama status, streamed over SSE.
- **Freshness is shown separately from health**, so a stale snapshot can never
  pass itself off as current state. Stale, degraded and unreachable are distinct
  and visible.
- **A merged model inventory** across every node, with digests, so you can see
  what is actually where rather than what you think you deployed.
- **Routing policy with dry-run simulation** — see which node a lane would pick,
  and why, before changing anything.
- **An Eval Lab** that runs prompt suites against your own models, with baseline
  regression checks, flakiness detection and failure clustering.
- **Every action becomes a durable `Run` record.** Export history as CSV, JSON
  or an HMAC-signed bundle, with a verification script that runs anywhere Python
  does.
- **Agents are locked down by default** — HMAC-signed requests, nonce replay
  protection and an action allowlist, with the telemetry boundary deliberately
  narrow.
- **Demo mode** seeds a complete synthetic fleet, safe to screenshot and share.

The complete list is in [docs/FEATURES.md](./docs/FEATURES.md).

## How it works

Vantage keeps three things apart on purpose, and the UI never blurs them:

| | |
| --- | --- |
| **Configured state** | what you told Vantage should exist |
| **Observed state** | what the last poll actually saw |
| **Derived state** | what the UI concludes, including how old the evidence is |

A FastAPI backend polls each node on a short interval, writes a snapshot, and
pushes the whole state to the browser over SSE. Nothing is cached optimistically,
and no action reports success it has not verified.

See [ARCHITECTURE.md](./docs/ARCHITECTURE.md) for the detail.

## Documentation

**Start here:** [Getting Started](./docs/GETTING_STARTED.md) ·
[Operator Guide](./docs/OPERATOR_GUIDE.md) · [Architecture](./docs/ARCHITECTURE.md) ·
[Features](./docs/FEATURES.md)

**Running it:** [Operations](./docs/OPERATIONS.md) ·
[Portainer Deployment](./docs/PORTAINER.md) · [Release Packaging](./docs/RELEASE.md) ·
[Changelog](./CHANGELOG.md)

**Security:** [Security Policy](./SECURITY.md) ·
[Threat Model](./docs/security/THREAT_MODEL.md) ·
[Agent Authentication](./docs/security/AGENT_AUTH.md) ·
[Audit Exports](./docs/security/AUDIT_EXPORTS.md) ·
[Security Audit](./docs/security/SECURITY_AUDIT.md)

**Extending it:** [Remote Agent Contract](./docs/AGENT_CONTRACT.md) ·
[Integrations](./docs/integrations/INTEGRATIONS.md) ·
[n8n Examples](./docs/integrations/N8N_EXAMPLES.md) ·
[Collector Plugins](./docs/integrations/COLLECTOR_PLUGINS.md)

**Project:** [Roadmap](./ROADMAP.md) · [Contributing](./CONTRIBUTING.md) ·
[Support](./SUPPORT.md) · [Screenshot Guide](./docs/SCREENSHOTS.md)

## Status

Vantage is pre-1.0 and built for a single operator running a handful of
machines. The test suite runs on every pull request, and the security posture is
documented in [SECURITY_AUDIT.md](./docs/security/SECURITY_AUDIT.md) rather than asserted.

What it is conservative about, deliberately: distributed control, host-level
remediation, and anything that would make your model hosts depend on Vantage
being alive.

Ollama is the only runtime with a built-in collector today. vLLM and llama.cpp
are the next ones planned — see [ROADMAP.md](./ROADMAP.md).

## License

[MIT](./LICENSE).
