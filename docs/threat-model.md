# Threat Model

## Trust boundaries

Repository files, issue text, pull-request text, comments, labels, dependency metadata, test output, provider output, and tool arguments are untrusted. The trusted computing base is the host API process, its configuration, the local Docker daemon, the selected runner image, the metadata database, and the artifact root. Docker isolation reduces risk; it is not a complete defense against kernel or daemon vulnerabilities.

## Protected assets

- GitHub and provider credentials.
- Host home, SSH keys, credential stores, browser profiles, source trees, and Docker control socket.
- Other run workspaces and artifacts.
- Trace integrity, benchmark manifests, hidden/holdout evaluator data, and report provenance.
- Host availability and bounded disk, CPU, memory, process, and log use.

## Threats and controls

| Threat | Primary controls | Verification |
| --- | --- | --- |
| Prompt injection in repository or GitHub content | Mark provenance as untrusted task data; fixed developer policy; no content promoted to system policy | Provider prompt assembly tests |
| Secret exfiltration | Secrets stay in trusted adapters; runtime environment allowlist; network disabled; redaction before persistence | Canary-secret integration test and persisted-store scan |
| Dependency script abuse | Separate preparation stage; explicit network policy; pinned image; cache provenance | Setup-policy tests |
| Network exfiltration | `--network none` for agent and tests by default | Container DNS and TCP negative tests |
| Docker takeover | Never mount `/var/run/docker.sock`; drop capabilities; no privileged mode | Command-construction and daemon inspection tests |
| Host path traversal | Resolve configured roots; reject absolute/parent paths; use structured Docker arguments | Traversal and forbidden-mount tests |
| Symlink escape | Resolve collection targets beneath workspace; do not follow escaping symlinks | Malicious symlink fixture |
| Archive traversal | Inspect member paths and types before extraction; reject absolute, parent, device, and unsafe link entries | Crafted archive tests |
| Fork bomb or runaway children | PID limit, non-root user, memory/CPU limits, timeout, container kill/remove | Process-tree timeout test |
| Disk exhaustion | Workspace quota where supported, output cap, artifact size cap, image and cache retention | Oversized output/artifact tests |
| Output flooding | Stream bounded chunks; truncate displayed payload; preserve bounded full artifact with marker | Output cap integration test |
| Command injection | No shell interpolation for infrastructure commands; declared task commands execute only inside container | Argument-boundary tests |
| Cross-run artifact access | Content-addressed root outside mounts; authorization by metadata reference | Cross-run retrieval tests |
| Hidden test leakage | Evaluator-only files never mounted into agent container | Mount-set inspection test |
| Browser script injection | Sanitize imported Markdown; no embedded HTML execution; React escaping and CSP | XSS fixtures and browser tests |
| Confused GitHub authority | Read and write capabilities separated; fresh explicit authorization; draft default | Adapter authorization tests |
| Malicious image/container | Pin references by digest for benchmarks; record provenance; least privileges | Manifest and environment fingerprint tests |
| Kernel/container escape | Document residual risk; recommend dedicated host/VM for hostile code; keep daemon patched | Operational checklist |

## Runner policy

Runtime containers use a numeric non-root UID/GID, read-only root filesystem when compatible, `no-new-privileges`, dropped capabilities, PID/CPU/memory limits, an explicit wall deadline, bounded output, and `--network none`. Only the disposable workspace is mounted. The mount target is fixed; source paths must resolve under HarnessForge's configured workspace root. Home, SSH, credentials, browser profiles, Docker socket, named pipes, devices, and unrelated paths are denied regardless of manifest content.

Cancellation sets the run to `cancelling`, terminates the provider request, kills the named container, waits a bounded grace period, force-removes it, captures all still-safe evidence, and transitions once. Startup reconciliation force-removes containers bearing an orphaned HarnessForge run label before recording recovery.

## Redaction

Configured literal secrets are transformed into match patterns in memory. Common token formats and approved custom expressions are also scanned. Redaction happens before logs, events, exceptions, command output, or reports are persisted. Replacements are visible as `[REDACTED:<rule>]`; events carry `redaction_applied=true` and rule identifiers without revealing the matched value. Binary artifacts are never assumed safe for inline display.

## Residual risk

Docker shares the host kernel on Linux and runs through a privileged daemon. A kernel, daemon, image, or virtualization escape may defeat these controls. Local execution of hostile repositories should use a dedicated patched machine or VM without valuable credentials. Disabling network cannot prevent every side channel. Resource quotas differ by Docker Desktop platform and are recorded so comparisons remain honest.

