# HarnessForge Plan

Updated: 2026-07-26 UTC

## Current objective

Build a reproducible, local-first laboratory that can define or import a pinned repository task, execute a provider-neutral coding harness in an isolated workspace, preserve an append-only trace and content-addressed artifacts, evaluate the patch, compare controlled variants, and export inspectable evidence.

## Current phase

Phase 6: release verification and externally gated evidence. The deterministic vertical slice, operational frontend, experiments, GitHub integration, optional OpenAI adapter, Docker-backed imported-run path, public benchmark catalogs, community files, and CI definitions are implemented. Remaining acceptance evidence requires a Docker daemon and, for public agent runs, explicitly configured provider credentials.

The implementation root is this directory. The surrounding Codex workspace contained no source repository or user changes. Available tools are Git 2.53, Node 24, npm 11, and Python 3.13. Docker is not installed or not on `PATH`; Docker-dependent verification remains an explicit environment gate, not a reason to weaken the runner contract.

## Architectural constraints

- The domain package has no FastAPI, SQLAlchemy, React, GitHub, Docker, or provider dependency.
- Every benchmark input is versioned and pinned to an exact 40-character commit SHA before checkout or execution.
- Agent execution is non-root, network-disabled by default, resource-bounded, and separated from dependency preparation.
- Run events are append-only and authoritative. Crashes add recovery events; they do not fabricate missing history.
- Raw dimensions remain visible. Any composite score is secondary and documented.
- GitHub reads use the API. GitHub writes require separate, contemporaneous authorization and default to draft pull requests.
- CI uses a deterministic fake provider and needs no paid API or private repository access.
- Windows, Linux, and macOS enter through `python scripts/hf.py`; essential flows are not Bash-only.

## Smallest end-to-end vertical slice

1. Validate a local fixture manifest.
2. Materialize its pinned fixture repository into a disposable workspace.
3. Drive one understandable agent loop with a scripted fake provider and typed tools.
4. Apply a deterministic parser fix, record sequenced events, and preserve the patch and command output as hashed artifacts.
5. Execute required tests, normalize metrics, and persist the evaluation.
6. Expose tasks, runs, events, artifacts, and health through FastAPI and server-sent events.
7. Display the real run state, trace, diff, tests, and metrics in React.
8. Reproduce the slice with `python scripts/hf.py demo` and verify it with `python scripts/hf.py check`.

## Verification gates

| Gate | Evidence command | Required outcome |
| --- | --- | --- |
| Domain | `python scripts/hf.py check --group backend-unit` | State, manifest, redaction, artifact, scoring, provider, and URL tests pass |
| API | `python scripts/hf.py check --group backend-integration` | Persistence, SSE, restart recovery, and report tests pass |
| Frontend | `python scripts/hf.py check --group frontend` | Lint, strict types, unit tests, and production build pass |
| Runner | `python scripts/hf.py check --group docker` | Success, failure, timeout, cancellation, output, traversal, and cleanup pass |
| Contract | `python scripts/hf.py check --group contract` | OpenAPI-derived frontend types are current |
| Browser | `python scripts/hf.py check --group e2e` | Desktop and mobile workflow passes against real local services |
| Release | `python scripts/hf.py check` | Every available gate passes; unavailable optional infrastructure is reported explicitly |

## Completed work and evidence

- Read the complete goal specification.
- Confirmed that both the goal handoff folder and current implementation workspace were empty and not Git repositories.
- Confirmed the local Git, Node, npm, and Python versions.
- Confirmed that Docker is unavailable on `PATH`.
- Selected a monorepo boundary and a deterministic first slice.
- Implemented framework-neutral entities, explicit state transitions, manifest validation, typed tools, redaction, artifact hashing, failure taxonomy, mechanical evaluation, and GitHub URL parsing.
- Implemented bounded subprocess execution, workspace containment, Docker command policy, a deterministic fake provider, and a real single-agent fixture loop.
- Implemented SQLite persistence, append-only sequenced events, restart reconciliation, FastAPI resources, SSE replay, evaluation retrieval, artifact downloads, and real demo seeding through application services.
- Implemented a constrained Docker runtime adapter with cleanup, timeout, cancellation, disk/output enforcement, non-root execution, dropped capabilities, read-only root, and network-off defaults; daemon-backed verification skips explicitly because Docker is unavailable.
- Added an Alembic migration chain verified through upgrade to head and downgrade to base on an empty SQLite database.
- Added GitHub REST repository/issue/pull import with rename resolution, exact commit pinning, rate context, untrusted provenance, token-safe errors, immutable snapshot persistence, and validated editable manifests.
- Added local-only contribution preparation for passing runs with a content-addressed patch, dedicated branch suggestion, commit message, draft PR body, and `prepared` authorization state.
- Implemented the responsive React workspace, task/harness editors, run detail, comparison, experiments, reports, settings, SSE trace filtering, evaluation gates, artifact downloads, and local contribution preparation against real APIs.
- Added a complete generated OpenAPI TypeScript contract and pinned npm lockfile.
- Added desktop/mobile Playwright workflows; 3 passed with 1 intentional desktop skip on 2026-07-26. Manual browser QA also verified no console errors and no mobile overflow.
- Added seeded paired experiment execution plus raw Markdown/JSON reports and decision recording.
- Added an optional OpenAI Responses adapter with multi-turn tool-result continuation, exact call-ID preservation, allowlisted settings, usage normalization, and secret-free errors.
- Enforced harness tool allowlists both in provider declarations and at execution time.
- Added a Docker process adapter for imported repositories, exact-SHA checkout, separated setup, offline agent commands, and runtime/image/resource fingerprints.
- Added a pinned SWE-bench Lite catalog with 10 development tasks, 3 sealed holdout tasks, and 3 coherent harness configurations. No result claim is made because the catalog is unexecuted.
- Live `python scripts/hf.py github-smoke` imported Astropy issue 12907 at exact SHA `d16bfe05a744909de4b27f5875fe0d4ed41ce607`; GitHub reported 56 unauthenticated requests remaining.
- Full backend gate on 2026-07-26: Ruff passed, mypy passed across 57 source files, and 65 non-Docker tests passed with 1 Docker test deselected and one external Starlette deprecation warning.
- Full frontend gate on 2026-07-26: ESLint passed, 2 Vitest tests passed, strict TypeScript and production build passed (1,641 modules), and Playwright passed.
- OpenAPI contract regeneration check passed. A clean temporary-source build produced a 68,733-byte wheel (`ae7f0626...`) and 59,242-byte source archive (`8c49e4d9...`) without packaging deprecation warnings.

## Current blockers

- Docker-dependent integration tests cannot execute until Docker Desktop or an equivalent daemon is installed and `docker` is on `PATH`.
- Public development and holdout runs require the Docker gate plus one explicitly configured real provider. No paid API request was made and no benchmark result was fabricated.
- The matching Playwright 1.62 browser download timed out locally; verification used the already installed Chromium bundle through a local-only executable override. CI installs the version-matched browser normally.
- This deep Windows output path prevents some tools from replacing files or spawning local package binaries. Verification used an isolated dependency mirror; the checked-in lockfile and source remain portable to a normal checkout.

## Next smallest coherent milestone

Execute Docker daemon tests and container builds, then run the 10-task development matrix with one pinned real provider. Review the development evidence before performing the sealed three-task holdout exactly once.

## Definition of done

- [x] Define or import a task pinned to an exact commit.
- [ ] Execute a real single-agent loop in a disposable Docker workspace. (implemented; daemon evidence blocked)
- [ ] Preserve trace, patch, commands, tests, and artifacts on every terminal outcome. (completed/failure paths are covered; cancellation before evaluation still needs daemon evidence)
- [x] Evaluate correctness, regressions, policy, usage, runtime, patch scope, and completion validity independently.
- [x] Compare two or more harness configurations on the same snapshot.
- [ ] Run paired, randomized, repeated experiments and separate development from holdout evidence. (execution/reporting implemented; public matrices unexecuted)
- [x] Export reproducible Markdown and JSON reports with raw results and artifact references.
- [x] Prepare a patch and draft pull-request description without unauthorized GitHub mutation.
- [ ] Operate every primary workflow through the responsive web application using real APIs. (deterministic workflow verified; Docker-backed imported runs remain gated)
- [x] Pass backend format, lint, type, unit, and non-Docker integration checks.
- [x] Pass frontend lint, strict types, unit, build, and Playwright checks.
- [ ] Pass Docker build, runner security, and deterministic smoke benchmark checks.
- [x] Verify empty-database migrations and clean-environment bootstrap.
- [x] Complete threat model, methodology, integration, provider, experiment, and release documentation.
- [x] Complete community files, accurate CI, verified screenshots, and release workflow definitions.
- [ ] Record benchmark task counts, variants, raw evidence, failures, limitations, and holdout separation.
