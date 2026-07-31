# Verification Plan

## Layered checks

- Domain unit tests cover manifests, transitions, tool contracts, redaction, GitHub URL parsing, evaluation gates, artifact hashes, and provider normalization.
- Application integration tests cover empty-database migrations, API persistence, SSE resume, deterministic agent flow, report export, and orphan reconciliation.
- Runner unit tests inspect generated Docker arguments, network policy, mount containment, output limits, traversal, cancellation, disk enforcement, and cleanup without requiring a daemon. The daemon-marked smoke test remains a separate environment gate.
- Frontend unit tests render the live workspace contract and accessible GitHub import form.
- Playwright tests run the real deterministic fixture through API and UI, inspect evaluation and patch evidence, prepare a local-only contribution, verify mobile navigation, and assert no horizontal overflow.

## Evidence retention

Release evidence includes command output, screenshots of the real run detail and mobile workspace, exported Markdown/JSON reports, and content-addressed artifact checksums. Machine-readable verification summaries are planned but are not currently emitted by `hf.py`.

## Failure policy

Unavailable Docker causes Docker-marked checks to report `blocked`, not `passed`. Paid provider tests are opt-in and never part of CI success. Tests are not deleted, skipped, or weakened to improve published results. A known platform limitation is documented alongside the exact failed command and smallest prerequisite needed.
