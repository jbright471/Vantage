# V1 Multi-Node Acceptance

## Supported topology

Vantage v1 supports one desktop-local control plane and one or more explicitly registered Linux model hosts on a trusted LAN or VPN.

- The browser UI stays on `127.0.0.1` by default.
- Each worker runs the systemd-managed Vantage agent on TCP `9110`.
- The operator installs each agent and adds its stable node ID and URL to `config/vantage.bootstrap.toml`.
- Vantage does not scan the LAN or silently enroll machines.
- New installations use HMAC-signed requests with timestamp and replay checks.

## V1 remote capabilities

- health, CPU, memory, GPU, Ollama, model, and recent-run observation
- deterministic capability checks
- prompt-suite eval execution, including scheduled evals
- model-placement visibility and capability-aware routing policy
- node quarantine and re-enable inside Vantage

Quarantine changes Vantage's configured use of the node. It does not stop a host, container, Ollama service, or agent.

## V1 non-goals

- LAN scanning or automatic enrollment
- Windows or macOS agent support
- arbitrary shell commands
- host/service restart or privileged remediation
- model pull, load, unload, copy, or delete actions
- public-internet agent exposure
- multiple active control planes

## Release acceptance checklist

- [x] A clean Linux install prompts for the shared secret without placing it in shell history.
- [x] The generated agent env defaults to HMAC and the v1 action allowlist.
- [x] The systemd service runs as a dedicated user with a read-only system boundary and no capabilities.
- [x] The setup wizard generates matching node identity, agent, firewall, and TOML registration guidance.
- [x] `python scripts/check_setup.py` verifies an HMAC-protected `/health` endpoint.
- [x] Polling and every interactive/scheduled remote model path use the same HMAC-aware transport.
- [x] Automated tests exercise an actual FastAPI agent contract through signed GET and POST requests.
- [x] Complete one clean install on a separate Linux host and retain redacted evidence of health, model inventory, one capability check, and the starter eval suite.
- [x] Verify the worker firewall permits TCP `9110` from the control-plane address and denies an unrelated LAN address.
- [x] Verify agent restart and control-plane restart both recover without re-registration.

## Clean external installation acceptance (2026-12-05)

A from-scratch install on a disposable Linux Mint 22.1 VM, 2 vCPU and 4 GB, installed
from the generated `vantage-v1.0.0.zip` rather than from a checkout. The host had no
prior Vantage: no unit, no `/opt/vantage`, no Ollama.

Mint was not chosen for convenience. The install documentation is written against
Ubuntu, so a distro nobody targeted is a better test of whether the packaged path works
for a stranger than the distro the author had in mind.

### What it cost

| Step | Time |
| --- | --- |
| Copy and extract the bundle | 1s |
| `sudo apt install python3-venv` (prerequisite, see below) | 16s |
| `bash deploy/agent/install.sh` | 14s |
| Re-running the installer over the existing install | 3s |
| Ollama and one 1B model, for the evidence below | 164s |

### What it found

Three blockers, none of which the test suite could have seen, because every test supplies
its own working environment. All three are fixed, each with a guard:

- **Shipped shell scripts carried CRLF.** The installer died on its second line, bash
  reading `set -euo pipefail\r`. The repository stores LF; a Windows working tree does
  not, and the release script copies the working tree.
- **The installer required `python3` but not the package that lets it create a virtual
  environment.** On Debian, Ubuntu and Mint those ship separately, so it failed eighty
  lines in, advising the operator to recreate a virtual environment that was never
  creatable.
- **A worker with no NVIDIA GPU reported no models at all.** `nvidia-smi` is absent, the
  GPU probe raised, the snapshot was marked errored, and model placements are recorded
  only from an unerrored snapshot. The model list arrived, was stored, and was discarded
  with nothing logged.

A fourth point is documentation rather than defect: the agent is unreachable until the
operator adds the firewall rule permitting the control plane on `9110`. The installer
prints that instruction as a closing line where it should be a numbered step.

### The evidence, after the fixes

| Item | Result |
| --- | --- |
| Health | `status=ok, node_id=vm-worker, auth=hmac`, through `scripts/check_setup.py --remote-agent-url` |
| Node state | `freshness: live`, `observed: healthy` |
| Model inventory | one model, reported with its digest and `available=True` |
| Capability check | passed in 5.36s, deterministic handshake returned `{"mode":"inference","json":true,"notes":"ok"}` |
| Starter eval suite | both cases ran: *Structured JSON handshake* passed, *Exact instruction following* failed |

The eval failure is recorded rather than explained away. A 1B model on two capped vCPUs
failing exact instruction following is the suite discriminating, not the product
breaking, and a suite where everything passes on any model would be worth less.

### What this is not evidence for

- **Hardware.** Inference was CPU-only on 2 vCPUs capped at 90%. The timings say the path
  works, not what it costs on a real worker.
- **A separate machine.** The VM is a separate host with its own LAN address, but it runs
  on the same physical machine as the control plane.
- **The published artifact.** The bundle was built locally; the released one is built on
  a Linux runner, which is why the CRLF fault never reached a published zip.

### Hardening confirmed on a host that had never run Vantage

Dedicated `vantage-agent` user, `ProtectSystem=strict`, `ProtectHome`, `PrivateTmp`,
`NoNewPrivileges`, an empty `CapabilityBoundingSet`, `IPAddressDeny=any` with only
loopback and the control-plane address allowed, and an environment file at mode `600`
owned by the agent user. HMAC by default, with the v1 action allowlist.

## Source-scoped access acceptance (2026-12-05)

Verified against two authorized workers on a trusted LAN: an Ubuntu 24.04 host and a
Pop!_OS 24.04 host. Addresses are given as the role each played.

Both workers restrict the agent at two independent layers:

- systemd `IPAddressDeny=any` with `IPAddressAllow` for loopback and the control-plane
  address only, so the unit itself refuses other sources even where no host firewall runs
- on the Ubuntu worker, additionally `ufw` with `9110/tcp ALLOW <control-plane-address>`

| From | To | Result |
| --- | --- | --- |
| control plane | worker A, `9110` | connected in 0.29s, then `HTTP 401 {"detail":"Agent request signature required"}` |
| unrelated LAN host | worker A, `9110` | timed out after 6.01s, packets dropped |
| unrelated LAN host | worker A, an allowed port | connected in 0.16s |
| unrelated LAN host | worker B, `9110` | timed out after 6.01s, packets dropped |
| unrelated LAN host | worker B, `22` | connected in 0.01s |

The last line of each pair is the control, and it is what makes the result mean anything:
the unrelated host can reach both workers on other ports, so the timeout on `9110` is the
source-scoping rule rather than an unreachable host or a service that was not running.

The permitted path also shows the agent is fail-closed. A connection from the control-plane
address is accepted at the network layer and then refused at the application layer unless
the request carries a valid signature, so reaching the port is not the same as being
served.

One finding worth keeping: a host firewall being inactive does not by itself mean a worker
is unscoped. The Pop!_OS worker has `ufw` disabled and is still restricted, because the
systemd layer is doing the work. Read the unit, not just the firewall.

## Authorized worker upgrade acceptance (2026-07-25)

An explicitly authorized existing Pop!_OS worker was upgraded from the legacy Vantage agent rather than treated as a clean-install substitute.

- the previous unit, environment, requirements, and agent source were retained in a root-only rollback backup
- the service now runs as the dedicated `vantage-agent` identity with a mode `600` environment, no capabilities, no new privileges, and a read-only system boundary
- HMAC health passed from the control plane after rotating the legacy mismatched credential through an SSH stdin-only token file
- systemd IP filtering is effective and restricts the service to loopback plus the configured control-plane address
- Vantage reported the node as `healthy` and `live`, observed two GPUs and two Ollama models, and completed a deterministic Gemma capability check
- explicit agent and control-plane restarts both recovered without re-registration

Both remaining gates were completed on 2026-12-05: the denial test from a genuinely unrelated LAN host, and the clean external-user installation with its starter eval suite. See the two sections below.

HMAC authenticates request contents but does not encrypt HTTP payloads. Use a trusted LAN with source-scoped firewall rules, or a trusted VPN/TLS tunnel, when prompts and responses require transport confidentiality.
