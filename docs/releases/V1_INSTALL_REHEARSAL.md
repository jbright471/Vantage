# v1.0.0 Install Rehearsal

A rehearsal of the operator install, run against the generated `vantage-v1.0.0.zip`
rather than against the checkout, to find the things only a stranger would hit.

Recorded: 2026-12-05. Host: Windows 11, Python 3.14.8, Docker 29.7.2 with the daemon
stopped. Every command was run from the extracted bundle, never from the repository.

## What it found

**The shipped default pointed the control plane at the wrong port.** Every default in
the bundle — `backend/app/config.py`, `backend/app/services/endpoint_overrides.py`,
both bootstrap configs, both environment templates and all three Compose files — used
`127.0.0.1:11400`. Ollama listens on `11434`. `11400` was a router port specific to the
machine Vantage was developed on.

The failure is quiet, which is why nothing caught it. `collect_local_snapshot` sets a
node's Ollama status to `error` when any configured endpoint fails, so a stock install
shows a node in error with an empty model list and no explanation. The tests never saw
it because every one of them passes its own endpoints in.

Two smaller signs of the same drift, found alongside it:

- `docker-compose.ghcr.yml` defaulted to **both** ports. Because one failing endpoint
  is enough to mark the node `error`, that guaranteed a permanent error state wherever
  only one port was bound.
- `docs/PORTAINER.md` told operators to give the remote agent `11400` while
  `docs/OPERATIONS.md` gave the same command `11434`. The agent's own default was
  already correct.

All of it is fixed, and `tests/scripts/test_shipped_defaults.py` now reads the files an
operator actually receives and fails if their defaults disagree with each other.

## Timings

The bundle is 196 files and 1,008 KiB, and every documented step is fast. The time in a
real install goes to the image build and to the decisions below, not to these commands.

| Step | Command | Time |
| --- | --- | --- |
| Build the bundle | `python scripts/build_release.py --version v1.0.0` | under 1s |
| Extract | — | 1s |
| Copy the production template | `cp .env.production.example .env.production` | 0.1s |
| Rotate the agent token | `python scripts/rotate_agent_token.py --apply` | 0.2s |
| Rotate control-plane secrets | `python scripts/rotate_control_plane_secrets.py --apply` | 0.2s |
| Verify the install | `python scripts/check_setup.py --env-file .env.production` | 3.3s |

One good result worth recording: all three scripts ran on a stdlib-only Python 3.14 with
nothing installed. An operator does not need to create a virtual environment or install
dependencies before they can generate secrets and check their setup.

## Manual decisions the operator has to make

These are the points where the documented steps stop and a judgement is required. Each
one is a place the docs could be clearer rather than a defect.

1. **Which Python.** Nothing says, and it matters: an operator who assumes they need the
   project's dependencies will build an environment they never use. Any Python 3.11+
   runs the three scripts.
2. **Whether to edit `config/vantage.bootstrap.toml`.** Step 7 of the install reads as
   mandatory. The shipped file is already valid for a single-node local install, so the
   edit is only needed to add worker nodes or to point at a non-default LLM endpoint.
3. **Whether to set `VANTAGE_EXTERNAL_API_TOKEN`.** `check_setup.py` warns that it is
   unset and says exactly what that costs — the protected integration automation routes
   return HTTP 503. Nothing else needs it.
4. **Which optional integrations to configure.** The rotation scripts leave the webhook,
   Slack, Discord and SMTP keys empty, and the setup check does not ask about them.
   That is correct, but it means a first install has no alerting unless the operator goes
   looking.

Nothing required was left unset. After the two rotation scripts, the only unset keys in
`.env.production` were the optional ones above.

## What the bundle does right

- **No secrets, no local paths, no real addresses.** 193 text files were scanned for
  Windows user paths, home-directory names, operator email addresses, real hostnames,
  RFC 1918 addresses and populated `VANTAGE_*` secrets. The only matches were
  placeholders, template interpolations, a regex in the release docs, throwaway values
  in the CI workflow, and the three CIDRs that make up the SSRF guard in
  `backend/app/services/integrations.py`, which belong there.
- **The live bootstrap config really is replaced.** The bundled
  `config/vantage.bootstrap.toml` is byte-identical to the shipped example, so private
  node URLs cannot reach a release artifact through it.
- **The environment templates survive packaging.** Both `.env.example` and
  `.env.production.example` are present, which the changelog records as a past failure.
- **`check_setup.py` fails for the right reason and warns about the rest.** With the
  Docker daemon stopped it failed on exactly that and left every other check readable.

## Not covered by this rehearsal

Stated plainly, because a rehearsal that overclaims is worse than none.

- **Starting the stack.** `docker compose -f docker-compose.prod.yml up --build -d` and
  the `/api/health/ready` check did not run: the Docker daemon was stopped on the
  rehearsal host. Image build time is therefore unmeasured.
- **A genuinely clean machine.** This host has the checkout, Node modules and a Python
  environment. The install only ever read the extracted bundle, but the host is not
  evidence that a machine without those would behave the same.
- **The external-host items** in `../architecture/V1_MULTI_NODE_ACCEPTANCE.md`: a clean
  external-user Linux install, the starter eval suite, and source-scoped denial from an
  unrelated LAN address.
- **A green security workflow for the release commit**, which cannot be true until the
  release branch is on the default branch.
