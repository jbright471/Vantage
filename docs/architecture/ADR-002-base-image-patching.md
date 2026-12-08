# ADR-002: Base-image pinning and patch currency

- Status: accepted
- Date: 2026-12-06

## Context

Vantage pins every base image by digest: `python:3.14-slim` for the backend, `node:26-alpine` and `nginx:stable-alpine` for the frontend. A digest pin makes a build reproducible — the same Dockerfile produces the same starting layers a year later — and it is what the release workflow builds the published GHCR images from.

A digest pin also freezes the operating system packages inside that layer. Debian keeps publishing fixes; the pinned digest does not receive them. So a pinned image needs some separate mechanism to stay patched, and Vantage has three. On 2026-12-06 the container scan reported **51 HIGH CVEs in `vantage-backend:latest` (debian 13.7)**, which is what prompted this record. All three mechanisms turned out to be inert:

**1. The in-Dockerfile upgrade is a static allowlist.** `Dockerfile.backend.prod` runs `apt-get install --only-upgrade` against a hand-written list of package names: `bsdutils libblkid1 liblastlog2-2 libmount1 libsmartcols1 libuuid1 login mount util-linux libpcre2-8-0 libssl3t64 openssl openssl-provider-legacy`. That list was assembled for an earlier round of util-linux and OpenSSL findings. The packages now flagged — `apt`, `libapt-pkg7.0`, `libzstd1`, `zlib1g` — are not in it, so the upgrade runs and fixes nothing relevant. The list only ever covers the CVEs that existed when somebody last edited it.

**2. Dependabot offers a tag jump, not a digest refresh.** A newer `python:3.14-slim` digest exists upstream (`f57c4c2…` against the pinned `51dafde…`). Dependabot has not proposed it. What it proposed instead was `python:3.14-slim` → `3.15-slim`, twice, in #42 and #46, and both were closed — reasonably, since a Python minor-version jump is not a security patch and deserves its own decision. Declining the tag bump yields nothing: the docker updater does not fall back to refreshing the digest within the tag you are on. The backend base has therefore not been refreshed since 2026-09-30.

**3. The scan no longer forces the question.** Until #49, `container-security` failed on any HIGH finding anywhere in the image, base layers included. That was noise — nothing in a pull request can fix a Debian CVE — so the gate was narrowed to Vantage's own dependencies and base-image findings became a report. The report is correct, and it removed the pressure that had been keeping the allowlist in mechanism 1 up to date. Nothing replaced that pressure until the issue-filing step first ran on 2026-12-06, opening #62.

None of the three is wrong on its own. Together they add up to an image that looks maintained and is two months stale.

## Decision

Keep the digest pins. Reproducibility of the published artifact is worth more than automatic drift, and an unpinned tag would mean the GHCR image for a given Vantage version changes over time, which defeats the point of tagging a release at all.

Change how patches arrive on top of the pin:

- **Replace the static `--only-upgrade` list with a blanket upgrade** in `Dockerfile.backend.prod` and `Dockerfile.backend`. A list of package names cannot cover a CVE in a package nobody has heard of yet, and the failure is silent — the step succeeds while fixing nothing. A blanket upgrade applies whatever Debian has fixed at build time, with no list to maintain. Both backend images do this now, and a guard test fails if `--only-upgrade` returns or if either image stops upgrading at all.
- **Take the digest that was already available.** The backend base moved from `51dafde…` to `f57c4c2…`, the current `python:3.14-slim`. That digest had been published and unclaimed because declining the `3.15-slim` tag bumps left no path to it. A guard test also fails if the two backend Dockerfiles ever pin different bases, since a bump touches one file and a reviewer has no reason to open the other.
- **Treat a Dependabot tag bump as a decision to make, not a notification to close.** Closing #42 and #46 was right on the merits and wrong in effect, because it left the base frozen. When a tag bump is declined, refresh the digest within the current tag in the same action, so declining the Python version does not also decline two months of security fixes.
- **Let #62 be the backstop.** The weekly scheduled scan files and closes one `base-image-cves` issue. That is the signal that a refresh is due; it is deliberately not a CI failure, because a pull request author cannot act on it and should not be blocked by it.

## Consequences

A blanket upgrade costs reproducibility *within* a pinned base: the same Dockerfile and the same base digest can now produce different package versions on different days. That is the trade being made, and it is the right way round — the pin guarantees which base you started from, which is what matters for provenance and for reasoning about an image after the fact; the upgrade guarantees you are not shipping known-fixed holes. Builds also get marginally larger and slower.

It does not make the image CVE-free. Findings with no Debian fix available remain, and they should: the point is that the ones with fixes get them, and the rest are visible in #62 rather than absent from everybody's attention. Those remaining findings are triaged in [base-image CVEs](../security/BASE_IMAGE_CVES.md), which records how many distinct defects the row count represents and which of them a running deployment could reach; that document is pinned to the base digest, so bumping the base fails its guard test and forces a re-triage.

It does not remove the judgement call on tag bumps. `3.15-slim` is still a decision about which Python the product targets, and should still be made on those grounds. What changes is that making it slowly no longer blocks patching.

This record exists because the interesting failure was not any one mechanism but the gap between them, and that gap is invisible in each file on its own. A future change to any of the three should check what the other two are still doing.
