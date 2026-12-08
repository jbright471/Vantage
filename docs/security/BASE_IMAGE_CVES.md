# Base-image CVEs: what the count means and which findings are reachable

The weekly container scan reports HIGH findings in the backend image's Debian layers, and the number is large enough to look alarming. This document says what the number actually counts, which of the findings could affect a running Vantage deployment, and how to redo the assessment rather than trust it.

It is deliberately separate from [`SECURITY_AUDIT.md`](./SECURITY_AUDIT.md), which is a dated audit of one commit and should not be rewritten as the world changes. This document is the standing assessment and is expected to be redone.

- Assessed against base digest: `sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604` (`python:3.14-slim`, debian 13.8)
- Assessed on: 2026-12-07, from the scheduled `container-security` scan
- Findings at that point: **47 HIGH, 0 CRITICAL** in the backend image; **0** in the frontend image

A guard test fails if the backend Dockerfiles stop pinning that digest, so a base bump forces this document to be revisited instead of leaving a stale triage in place. That alarm exists because this document is itself a hand-written list of CVE numbers, which is the failure mode [ADR-002](../architecture/ADR-002-base-image-patching.md) was written about.

## The count is rows, not vulnerabilities

47 is a row count. Those rows are **11 distinct CVEs** affecting **18 packages**: Trivy reports a CVE in a source package once per shared library built from it, so one util-linux defect appears nine times.

| Family | CVEs | Rows | Packages |
|---|---|---|---|
| util-linux | CVE-2026-76642, CVE-2026-78408, CVE-2026-78409, CVE-2026-78410 | 36 | `bsdutils`, `libblkid1`, `liblastlog2-2`, `libmount1`, `libsmartcols1`, `libuuid1`, `login`, `mount`, `util-linux` |
| ncurses | CVE-2025-69720 | 4 | `libncursesw6`, `libtinfo6`, `ncurses-base`, `ncurses-bin` |
| sqlite | CVE-2026-119373, CVE-2026-119374, CVE-2026-119379 | 3 | `libsqlite3-0` |
| systemd | CVE-2026-16742 | 2 | `libsystemd0`, `libudev1` |
| acl | CVE-2026-54369 | 1 | `libacl1` |
| perl | CVE-2026-9538 | 1 | `perl-base` |

Four util-linux CVEs account for 36 of the 47 rows.

**None of the 11 has a published Debian fix.** Every row's `Fixed Version` column is empty, and the statuses are `affected` and `fix_deferred`. This is the floor for the current base, not a backlog of patches nobody applied: the blanket `apt-get upgrade` in both backend Dockerfiles takes every fix Debian has published at build time.

## The container the findings sit in

Most of the table is decided by privileges the backend container does not hold. From `Dockerfile.backend.prod` and `docker-compose.prod.yml`:

- `USER 10001:10001` — not root
- `cap_drop: ALL`, with no `cap_add`
- `security_opt: no-new-privileges:true`
- `read_only: true`, with one writable `tmpfs` at `/tmp` capped at 16 MB
- not `privileged`

## Reachability, by family

**util-linux — 36 rows, not reachable.** All four CVEs are mount and namespace privilege defects: a failed external mount helper still running privileged `X-mount` post-hooks, `nsenter --join-cgroup` leaking root cgroup migration authority, `X-mount.subdir` detached-tree resolution escaping through intermediate symlinks, and restricted bind mounts failing to pin their source. Each requires performing a mount or entering a namespace. With `cap_drop: ALL` the process holds no `CAP_SYS_ADMIN`, so `mount(2)` and `setns(2)` are unavailable, and `no-new-privileges` prevents regaining them through a setuid binary.

**sqlite — 3 rows, not reachable.** This is the family to check rather than wave through, because SQLite is Vantage's only database. Two CVEs require **FTS5** (a heap overflow via a crafted index, and code execution via a corrupted index) and one requires **session changesets**. Vantage creates no FTS5 virtual tables, consumes no changesets, and calls no `load_extension`. There is no file-upload surface at all: no `UploadFile`, no multipart handling, and no `ATTACH DATABASE` anywhere in the backend, so no foreign database file or changeset can reach the library. The database is created and written only by Vantage through SQLAlchemy. Eval prompts and responses do reach SQLite as statement parameters, but these defects are in index and changeset structure, not in parameter values.

**systemd — 2 rows, not reachable.** `systemd-homed` local privilege escalation through missing home-record signature verification. `libsystemd0` and `libudev1` are transitive library dependencies of the Debian base; no systemd runs in the container and `systemd-homed` is not installed.

**ncurses — 4 rows, not reachable.** A buffer overflow that may permit code execution, reached by a terminal program parsing crafted terminfo. The container runs no interactive terminal application; these libraries are base-image furniture that nothing in the image invokes.

**acl — 1 row, not reachable.** Symlink traversal privilege escalation through libacl functions, which requires a process calling ACL functions on attacker-influenced paths. Vantage calls none, and the root filesystem is read-only apart from the 16 MB tmpfs.

**perl — 1 row, not reachable.** `Archive::Tar` denial of service through a crafted tar header. No Perl runs in the container and nothing unpacks tar archives there. Debian records it as `fix_deferred`.

## What this does not claim

- Not that the image is CVE-free. Eleven real defects are present in libraries the image ships.
- Not that the packages should stay unpatched. They are upgraded on every build; Debian has published nothing to apply.
- Not that these CVEs are harmless generally. The util-linux ones are real on a host that performs mounts, which is a question about an operator's own machines and about the worker nodes the agent runs on, not about this image.
- Not a permanent result. It describes one base digest on one date.

## Redoing this

The assessment is two questions: what does the scanner find now, and can anything in the image reach it.

Scan the built image:

```bash
docker build -f Dockerfile.backend.prod -t vantage-backend:latest .
trivy image --severity HIGH,CRITICAL --ignore-unfixed vantage-backend:latest
```

`--ignore-unfixed` answers the question that matters most quickly: anything it prints has a published fix and means a rebuild is overdue. Drop the flag to see the full floor.

For the reachability half, the checks behind the table above are greps over the tracked tree, and each one is a claim that can be falsified:

```bash
grep -rniE "fts[45]|USING fts|changeset|sqlite3_session|load_extension" --include="*.py" backend/ agent/ migrations/
grep -rniE "UploadFile|File\(|multipart|ATTACH DATABASE" --include="*.py" backend/
grep -nE "^USER" Dockerfile.backend.prod
grep -nE "cap_drop|cap_add|no-new-privileges|read_only|privileged" docker-compose.prod.yml
```

The first two should return nothing relevant, and the last two should still show a non-root user with all capabilities dropped. If any of that changes, the reachability conclusions above change with it.

## The signal worth watching

Not the total. A row appearing in this report **with** a `Fixed Version` is the only line anyone can act on, and it means a rebuild is due. The scheduled scan keeps one open issue carrying the current report, which is where that will show up first.
