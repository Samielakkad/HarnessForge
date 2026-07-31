# HarnessForge Decisions

## ADR-001: Pure domain core with adapter boundaries

- Date: 2026-07-26
- Status: accepted
- Context: HTTP, persistence, Docker, GitHub, and model providers all evolve independently and must remain testable without external services.
- Options: framework-owned models; shared ORM models; pure typed domain with ports.
- Decision: use Python dataclasses, enums, and protocols in `packages/domain`. FastAPI schemas, SQLAlchemy records, Docker processes, GitHub responses, and provider streams map at adapter boundaries.
- Consequences: mapping code is explicit, domain tests stay fast, and PostgreSQL or alternate providers can be added without rewriting policies.
- Revisit when: mapping overhead obscures rather than protects invariants.

## ADR-002: SQLite plus SQLAlchemy and Alembic

- Date: 2026-07-26
- Status: accepted
- Context: local-first operation needs zero-service startup while retaining a path to PostgreSQL.
- Decision: use SQLite with WAL mode and SQLAlchemy 2 repositories. Keep portable column types and migrations.
- Consequences: local setup is simple; write serialization and artifact bytes remain outside the database.
- Revisit when: concurrent run volume exceeds SQLite's operational envelope.

## ADR-003: Server-sent events for live traces

- Date: 2026-07-26
- Status: accepted
- Context: the browser consumes an ordered, server-to-client event stream; commands such as cancel remain ordinary authenticated HTTP mutations.
- Decision: use SSE with sequence-based resume through `Last-Event-ID`.
- Consequences: reconnection is simple, proxy behavior is mature, and the append-only database remains the replay source.
- Revisit when: bidirectional low-latency messaging becomes a measured requirement.

## ADR-004: Docker CLI adapter with no socket mount

- Date: 2026-07-26
- Status: accepted
- Context: the host orchestrator needs to create containers, but task code must never access Docker control or unrelated host state.
- Decision: the trusted host service invokes the local Docker CLI. Task containers receive only a disposable workspace bind mount, never the Docker socket, credentials, home, or browser state.
- Consequences: Docker Desktop works cross-platform; the host service remains security-sensitive and must validate every path and argument.
- Revisit when: a proven local isolation backend offers stronger containment with equivalent portability.

## ADR-005: Preparation and execution are separate stages

- Date: 2026-07-26
- Status: accepted
- Context: dependencies may require network access while the coding agent must be offline by default.
- Decision: preparation uses a separately declared command and network policy, produces a content-addressed cache, then agent execution starts in a fresh network-disabled container with no secrets.
- Consequences: cache provenance and image digest become part of the environment fingerprint.
- Revisit when: repository-specific preparation cannot be cleanly separated; such exceptions must be explicit manifest policy.

## ADR-006: GitHub writes are a distinct authorization capability

- Date: 2026-07-26
- Status: accepted
- Context: import and patch preparation are routine; pushes, comments, and pull requests mutate external state.
- Decision: read tokens stay in the trusted API process and never enter traces or runners. Export objects begin `prepared`; each write requires a fresh request carrying explicit authorization and defaults to a draft PR on a dedicated branch.
- Consequences: a successful run can prepare contribution material without implying any remote action occurred.
- Revisit when: an organization supplies a stricter approval workflow.

## ADR-007: Reports expose dimensions, not an opaque rank

- Date: 2026-07-26
- Status: accepted
- Context: composite scores can hide test regressions or policy violations.
- Decision: correctness, regressions, safety, runtime, usage, calls, patch scope, and interventions are primary. Optional composites require a versioned formula and cannot override hard gates.
- Consequences: comparisons are more verbose but auditable.
- Revisit when: users demonstrate a decision workflow that benefits from a documented secondary summary.

