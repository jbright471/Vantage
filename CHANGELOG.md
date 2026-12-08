# Changelog

All notable Vantage changes are tracked here.

This project follows a pragmatic Keep a Changelog style and uses semantic versioning once public releases begin.

## [Unreleased]

### Added

- A triage of the base-image CVEs the container scan reports, at `docs/security/BASE_IMAGE_CVES.md`. The scan reports 47 HIGH findings in the backend image and that number on its own tells a reader nothing: the 47 rows are 11 distinct CVEs across 18 packages, because Trivy reports a source-package CVE once per shared library built from it, and four util-linux defects account for 36 of the rows. None has a published Debian fix, and none is reachable in a running deployment — the util-linux mount and namespace defects need capabilities the container drops, the three SQLite defects need FTS5 or session changesets that Vantage neither creates nor accepts, and no systemd, Perl or terminal program runs in the image. The document records the method as well as the result, and a guard test fails if the Dockerfiles stop pinning the digest it was assessed against, so a base bump forces a re-triage instead of leaving a stale list of CVE numbers behind — the same decay `ADR-002` records for the package allowlist it replaced.

### Security

- `SECURITY.md` no longer tells readers the build upgrades "the selected util-linux, PCRE2, and OpenSSL packages". That was the allowlist removed in #63, so the posture document was describing a mechanism the repository no longer had, and the release security checklist now has an explicit `--ignore-unfixed` scan step and a re-triage item for when the base digest moves.
- The backend image applies every security fix Debian has published, instead of a hand-written list of package names. The previous `apt-get install --only-upgrade` line named the packages from an earlier round of util-linux and OpenSSL findings, so when the next CVEs landed in `apt`, `libapt-pkg7.0`, `libzstd1` and `zlib1g` the step kept succeeding and fixing nothing. The base digest also moved to the current `python:3.14-slim`, which had been published and unclaimed because declining the `3.15-slim` tag bumps left no path to it. `ADR-002` records why the image went two months unpatched with three mechanisms supposedly keeping it current, and guard tests fail if the named-package upgrade returns, if either backend image stops upgrading, or if the two pin different bases.

### Changed

- The release bundle carries operator documentation only. v1.0.0 shipped 38 markdown files to anyone who downloaded it, including the maintainer's release checklist, the internal multi-node acceptance evidence, the install rehearsal record, the community announcement drafts, a shot list for a promo video, the CI workflows and the pull request template. The bundle is now 25 markdown files, all of them for somebody installing or integrating Vantage; the security record (`SECURITY.md`, the threat model, the audit and the machine-readable findings) stays on purpose, and a guard test fails if maintainer documentation reaches the archive again, or if anything an operator needs stops reaching it.
- `docs/RELEASE.md` is maintainer process only. It previously mixed that with **Operator Install From Bundle** and **Public Demo From Source**, which are the steps the release notes tell operators to follow; both moved to `docs/OPERATIONS.md`, where operator documentation lives and which the bundle ships.
- Three documents nothing linked to are reachable again: the single-operator authentication ADR and the action idempotency keys are linked from `docs/ARCHITECTURE.md`, and the mTLS research is linked from the deferred-decisions summary. `docs/walkthrough/INSTALL_WALKTHROUGH.md` is now `VIDEO_SCRIPT.md`, because it reads as an install guide and is a shot list for a video.

### Fixed

- The release workflow publishes the release notes as the release body. v1.0.0 published with an empty body because `release.yml` attached the bundle and checksums but never passed a body, so the public page was a bare title and two download links. The notes are now resolved in the build job, before any image or release is published, and a missing or empty notes file fails the run; the test suite requires a notes file for whatever version `CHANGELOG.md` names, so the gap cannot reach a tag.
- The project declares the version it released. `pyproject.toml` and `frontend/package.json` both still read `0.1.0` after v1.0.0 shipped, so `pip show vantage`, the npm metadata and the backend SBOM all reported a pre-1.0 project. The release workflow takes its version from the tag, which is why nothing caught it; the test suite now requires both files to match the newest released version in `CHANGELOG.md`.
- Links in a published release body resolve. A release page is not served from the directory the notes live in, so the notes' repository-relative links published broken: GitHub resolves them against `/<owner>/<repo>/blob/<tag>/`, which turned `../RELEASE.md` into a URL with no ref in it. Staging now rewrites them to absolute, tag-pinned repository URLs, and a link to a file that does not exist fails the build instead of publishing a 404.

## [1.0.0] - 2026-12-05

### Added

- Fail-closed single-operator authentication with signed HttpOnly sessions, CSRF protection, Bearer support for trusted scripts, login throttling, and a dedicated browser login gate.
- Shared rate/concurrency gates and bounded prompt, suite, output-token, and response sizes for costly LLM and eval operations.
- Threat model, authentication ADR, comprehensive security audit, machine-readable findings, Dependabot configuration, and a scheduled security workflow covering Gitleaks, dependency review, npm/pip/OSV audits, Semgrep, CodeQL, Trivy, and CycloneDX SBOMs.
- Safe operator/session and agent secret-rotation helpers plus regression coverage for missing and weak authentication configuration.
- Explicit routing evaluation-evidence states (`validated`, `failed`, `unverified`, `stale`) surfaced on every dry-run decision, with `allow_unverified` and `allow_stale_evidence` opt-ins, an optional `required_eval_suite_id` scope, and a configurable `eval_evidence_max_age_seconds` recency window.
- An install path that does not require PowerShell: a POSIX shell installer for the remote agent, and shell-equivalent commands throughout the operator documentation.
- Published container images on GitHub Container Registry with a `docker-compose.ghcr.yml` stack, so a first run no longer has to build images locally.
- Documentation guards in the test suite: every repository-relative link has to resolve, and every fenced command block has to name the shell it is written for.
- Tests for the setup checker and the secret-rotation helpers, which previously had none.
- Backend coverage for the scheduled report worker, the SSE event broker, and remote-agent client construction. Each was under 60%; each is now fully covered, including the line that keeps agent authentication on HMAC rather than falling back to a bearer header.
- A guard that the defaults shipped in code, bootstrap config, both environment templates, and all three Compose files agree with each other.

### Changed

- Routing rules with a minimum eval pass rate now reject nodes that have no in-scope evaluation evidence instead of treating silence as a pass, and pass rates are scoped to the required suite, the digest the node currently serves, and the recency window.

- Development services now bind to loopback by default; production publishes only the frontend and keeps the backend internal.
- Development and production containers now run as non-root; production adds read-only filesystems, dropped capabilities, `no-new-privileges`, and bounded temporary filesystems.
- Container bases and GitHub Actions are pinned immutably, release builds use tracked files only, and the frontend/Python dependency graphs are clean under the configured audits.
- Setup, operator, contributor, and release documentation now reflects mandatory operator/session secrets and authenticated browser access.
- The development Compose stack now keeps SQLite in a `vantage_dev_data` volume at `/data/vantage.sqlite3` instead of the bind-mounted checkout, so the non-root backend can write it on Linux hosts. Existing development data in `./vantage.sqlite3` is no longer used by default; set `VANTAGE_DATABASE_URL=sqlite+pysqlite:///./vantage.sqlite3` to keep using it where the host permits.
- **The default local Ollama endpoint is now `http://127.0.0.1:11434`, Ollama's own port, instead of `http://127.0.0.1:11400`.** The old default was a router port specific to the machine Vantage was developed on, so a stock install polled a port nothing was bound to, listed no models, and reported the node's Ollama status as `error` with nothing on screen explaining why. If a router fronts your endpoints, set `VANTAGE_LOCAL_OLLAMA_BASE_URLS=http://127.0.0.1:11400` or put the URL in `config/vantage.bootstrap.toml`; existing installs that relied on the old default need that one line.
- `docker-compose.ghcr.yml` no longer defaults to two endpoints. A node's Ollama status is `error` if any configured endpoint fails, so shipping both ports guaranteed a permanent error wherever only one was bound.
- The README now introduces Vantage to someone who has never heard of it, leading with what it observes rather than with a feature list.
- Operator documentation moved under `docs/`, leaving a navigable repository root.
- `EvalsPage.tsx` and the frontend API client were split behind stable boundaries, with the existing frontend suite as the guard. No behaviour change.
- API responses no longer carry raw host error text; failures are described without leaking paths, addresses, or exception detail.
- The login-failure table is bounded, so repeated failed logins can no longer grow memory without limit.
- Secret rotation now revokes the previous secret instead of leaving it valid alongside the new one.

### Fixed

- Release bundles now retain the required environment templates and other tracked dotfiles on Linux runners.
- The `desktop-local` browser smoke test, which failed on every run because the development backend could not create its SQLite database in the bind-mounted checkout. Its readiness check now also waits for the frontend.
- A demo-data guard that failed for one second in every sixty. It searched for the literal `10.`, which a serialized timestamp carries whenever its seconds field happens to be 10, so the suite went red on a clock rather than on a leak. Addresses are now parsed rather than matched as substrings.
- Live polling no longer overwrites demo mode's synthetic state.
- The three commands printed on the landing page now work as written.
- The operator guide drawer shown in the README screenshot.
- The setup report no longer prints secret values, and the setup script stays parseable.

### Security

- Refresh the pinned nginx runtime image to address the HIGH findings exposed when the frontend image scan resumed.
- Refresh the installed PCRE2 package during development and production backend image builds to receive the fix for CVE-2026-103111.
- Require `certifi>=2026.10.19` in both Python dependency manifests to exclude the vulnerable transitive release reported by OSV (PYSEC-2026-4320).
- Align dependency audits, browser smoke tests, and release validation with the Node 26 container build environment.
- Closed the unauthenticated control-plane, remote-agent, and integration fail-open paths.
- Restricted webhook delivery with exact allowlists, DNS/address validation, redirect denial, private-network opt-in, timeouts, and persisted-URL redaction.
- Added strict browser response headers, API no-store behavior, safe cookie controls, and authenticated production DAST verification.
- Moved the backend base image to `python:3.14-slim` on Debian 13.7, clearing 13 HIGH/CRITICAL findings in `perl-base`, `libpcre2-8-0`, `libsqlite3-0`, and `gzip`.
- Added `anyio>=4.14.2` to both dependency manifests so resolution cannot select a release affected by GHSA-82r6-8w77-94w6 or GHSA-5p39-cfhj-2xmp.

## [0.1.0] - 2026-05-13

### Added

- Visibility-first local AI command center with Nodes, Runs, Models, Routing, and Evals surfaces.
- FastAPI backend, SQLite persistence, React/Vite frontend, Docker Compose development environment, and production Compose deployment path.
- Remote Linux node agent contract with shared-token authentication.
- SSE full-state streaming, bounded snapshot pruning, run CSV/JSON exports, and operator guide drawer.
- Eval Lab, Eval Intelligence, routing policy control, guided remediation, production packaging, Portainer guide, setup checker, release bundle script, and GitHub release workflow.
- Demo mode behind `VANTAGE_DEMO_MODE=1` with safe synthetic nodes, models, runs, warnings, eval data, and routing policies.
- Dismissible in-app onboarding checklist for first-run operator setup.
- First-run setup wizard that generates token, node registry, local Ollama, and verification snippets without mutating local files.
- Static product microsite under `docs/product/`.
- Product-ready install walkthrough script and shot list under `docs/walkthrough/`.
- Open-source repository assets: MIT license, support guide, code of conduct, issue templates, pull request template, screenshot guide, and release announcement template.
- Public-safe tracked bootstrap defaults with the example remote worker disabled until operators configure their own agent URL.
- Configurable remote-agent identity through `VANTAGE_AGENT_NODE_ID`.

### Changed

- README, Roadmap, Operator Guide, Security, and Release documentation now describe the public/open-source operating model.
- First-run quickstart now starts in demo mode to avoid polling real or placeholder infrastructure.

### Removed

- Machine-specific legacy `deploy/remote-worker` assets from the tracked release surface.
