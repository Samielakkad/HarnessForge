# Security Policy

## Reporting

Do not open public issues for vulnerabilities, secret exposure, sandbox escapes, unsafe artifact collection, or credential propagation. Use GitHub private vulnerability reporting for the project repository. If private reporting is unavailable, contact the maintainers through the private channel listed in the repository profile and include only the minimum reproduction evidence.

Do not include real tokens, private source, personal data, or an actively exploitable public endpoint in a report. Maintainers will acknowledge a valid report when an official private channel is available; no fixed response SLA is promised for this pre-1.0 project.

## Supported versions

Only the latest unreleased `main` revision is currently supported. Security fixes will be called out in `CHANGELOG.md` when releases begin.

## Boundary

Docker isolation reduces risk but is not a hardened virtual-machine boundary. Run malicious or unknown repositories only on a dedicated host with current Docker security updates, no unrelated credentials, runtime network disabled, and the documented resource policy. GitHub and provider tokens belong only in trusted host adapters and must never enter task containers.
