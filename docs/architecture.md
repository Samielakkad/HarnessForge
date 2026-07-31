# Architecture

## System shape

HarnessForge is a local monorepo with a pure domain center and replaceable adapters.

```text
React web app
    | REST mutations/queries + SSE replay
FastAPI application
    | application services and typed ports
domain policies <-> SQLAlchemy repositories
    |                 |-> SQLite metadata
    |                 |-> content-addressed artifact store
    |-> provider adapter (fake, optional real)
    |-> workspace + Docker runner adapter
    |-> evaluator adapters
    |-> GitHub API adapter
```

The web application never talks directly to Docker, GitHub, a provider, or the artifact filesystem. The API process owns orchestration and persists every accepted event before streaming it.

## Ownership boundaries

```text
apps/api/            HTTP, SSE, dependency wiring, migrations, background run coordinator
apps/web/            Operational React interface and generated API contract
packages/domain/     Entities, value objects, transitions, validation, failure taxonomy, ports
packages/runner/     Workspace lifecycle, Docker command construction, process control
packages/providers/  Provider-neutral stream types, fake provider, optional real adapters
packages/evaluators/ Mechanical correctness, patch, policy, usage, and report analysis
packages/github/     URL parsing, API reads, provenance, patch and draft PR preparation
benchmarks/          Schemas, deterministic fixtures, development manifests, holdout boundary
scripts/             Cross-platform bootstrap, start, check, demo, cleanup diagnostics
```

Dependencies point inward. Packages may depend on `domain`; `domain` does not import other packages. Adapters return domain values or explicit errors rather than leaking framework exceptions.

## Core model

- `RepositorySnapshot` identifies the canonical repository, exact base SHA, retrieval provenance, and local content hash.
- `TaskManifest` is an immutable, versioned execution contract including commands, constraints, budgets, and evaluator configuration.
- `HarnessConfig` versions prompt, tool, planning, context, memory, verification, provider settings, and budgets.
- `Run` pins all immutable inputs and owns one validated lifecycle state.
- `RunEvent` is append-only, strictly sequenced per run, UTC timestamped, redacted before persistence, and may reference hashed artifacts.
- `Artifact` stores SHA-256, size, media type, provenance, retention, and a content-addressed storage key.
- `Evaluation` retains raw evaluator output, normalized metrics, hard gates, versions, and separate agent/infrastructure failures.
- `Experiment` pins its hypothesis before execution, baseline and variants, task set, repeat strategy, randomized order, revisions, results, and decision.
- `GitHubExport` is prepared contribution material plus an explicit authorization and remote-result state.

Identifiers are UUIDv7-compatible strings when the runtime supports them, otherwise UUIDv4. Timestamps are stored as timezone-aware UTC and localized only in the browser.

## Run state machine

```text
created -> preparing -> ready -> running -> evaluating -> completed
             |           |         |           |
             +-----------+---------+-----------+-> cancelling -> cancelled
             +-----------+---------+-----------+-> failed
             +-----------+---------+-----------+-> timed_out
             +-----------+---------+-----------+-> policy_blocked
```

`created` may also fail validation before preparation. Terminal states never transition. Replaying the same transition to the current state is idempotent. Conflicting transitions return a typed error and append no state-change event.

On service start, the coordinator queries nonterminal runs. A run with no live, owned worker is marked `failed` with failure category `evaluator_infrastructure_failure` or `environment_setup_failure` according to its last durable phase, and a `recovery` event records the last known sequence boundary. Version 1 does not pretend to resume an opaque provider stream after process loss.

## Run transaction boundaries

1. Validate all task and harness inputs before cloning.
2. Persist `Run(created)` and event sequence 1 in one transaction.
3. Transition state and append its event atomically before starting each external phase.
4. Persist tool requests before execution and tool results after redaction and artifact offload.
5. Collect the final patch from the disposable workspace before cleanup on every terminal path.
6. Evaluation reads immutable artifacts and appends versioned results.
7. Cleanup is idempotent and its outcome is an event, never a prerequisite for retaining evidence.

## Artifact design

Bytes are written to a temporary file beneath the configured artifact root, hashed while streaming, size-checked, fsynced, and atomically moved to `sha256/<first-two>/<digest>`. Metadata references are transactional. Retrieval rehashes content when configured and always supplies the stored digest. Paths from a task container are normalized, resolved beneath the disposable workspace, checked for symlink escape, and copied without following unsafe links.

## Live delivery

SSE endpoints emit the same persisted envelope used for replay. Event IDs are run-local sequence numbers. Reconnect sends `Last-Event-ID`; the server resumes from the next durable sequence. Heartbeats carry no fabricated domain event. Slow clients do not block run persistence.

## Provider contract

A provider consumes ordered role-aware messages, strict tool declarations, model settings, a cancellation signal, and a deadline. It streams normalized assistant text, reasoning summaries when legitimately supplied, tool calls with stable IDs, usage deltas, and a structured completion. Errors declare retryability. Labels are metadata, not capability assumptions. The fake provider scripts exact events for CI.

## Environment fingerprint

Each run records the HarnessForge application revision, harness version, task revision, repository SHA, container image digest, platform, Docker version, provider/model label, evaluator versions, resource policy, and approved nonsecret environment keys. Secret values are never fingerprinted or persisted.

