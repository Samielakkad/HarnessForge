# HarnessForge

HarnessForge is a local-first product for testing coding agents before you trust their code. Give an agent a repeatable coding task, choose how it should work, then review the test result, code changes, and complete activity record in one place.

It is built for developers and AI teams who need evidence, not a single opaque score. Every evaluation pins the repository state and keeps tests, safety checks, tool calls, patch scope, failures, and artifacts inspectable.

![HarnessForge evaluation result showing passing checks, code changes, and agent activity](docs/assets/run-detail.png)

## What works

- Define a validated task or import a GitHub repository, issue, or pull request through the REST API.
- Resolve canonical repository metadata and pin an exact commit before execution.
- Run a provider-neutral, multi-turn single-agent loop with enforced tool allowlists, a deterministic fake provider, and an optional OpenAI Responses adapter.
- Execute processes and Docker commands with explicit time, output, disk, CPU, memory, PID, path, mount, user, capability, and network policy.
- Replay an append-only trace over resumable SSE and retrieve verified content-addressed patches.
- Evaluate executable tests, regressions, patch validity, scope, completion, usage, and policy as separate dimensions.
- Compare compatible runs and execute seeded, randomized paired experiments with Markdown and JSON reports.
- Prepare a local patch, branch suggestion, commit message, and draft PR body without mutating GitHub.

## Architecture

```text
React + TypeScript operational UI
             |
        REST + SSE
             |
FastAPI application services -- SQLite / Alembic
       |          |          |           |
 pure domain   providers   evaluators   GitHub API
       |
 workspace + bounded process + Docker CLI adapters
       |
 content-addressed artifact store
```

The domain package imports no FastAPI, SQLAlchemy, React, Docker, GitHub, or provider implementation. External systems are adapters behind typed boundaries. See [architecture](docs/architecture.md), [threat model](docs/threat-model.md), and [benchmark methodology](docs/benchmark-methodology.md).

## Quick start

Prerequisites: Python 3.12, Node 22+, Git, and Docker Desktop for container-backed runner checks.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
cd apps/web
npm ci --no-audit --no-fund
cd ../..
.\.venv\Scripts\python.exe scripts\hf.py demo
.\.venv\Scripts\python.exe scripts\hf.py serve
```

On Linux or macOS, replace `.\.venv\Scripts\python.exe` with `.venv/bin/python`. Open [http://127.0.0.1:5173](http://127.0.0.1:5173). The first screen is the live workspace. The deterministic demo requires no account, token, or paid API.

Run all available checks:

```text
.\.venv\Scripts\python.exe scripts\hf.py check
```

Docker checks report an explicit skip when the executable is absent. To run only a group, use `--group backend`, `frontend`, or `docker`.

An opt-in live GitHub read can be reproduced with `.\.venv\Scripts\python.exe scripts\hf.py github-smoke`. It imports a pinned public Astropy issue through the GitHub API and performs no remote mutation.

## Reproducible demo

`.\.venv\Scripts\python.exe scripts\hf.py demo` validates `benchmarks/fixtures/parser-regression.yaml`, materializes its exact fixture commit, executes a scripted provider through the real tool loop, applies a parser repair, runs tests, saves the patch and trace, evaluates mechanical gates, removes the workspace, and prints the run ID, state, base SHA, and pass result.

The fixture base is `3e60df71fa84835c2d51bf392c227fb9225cc24b`. CI uses the same no-credential path.

## Security warning

Repositories, issues, pull requests, comments, tests, and dependencies are untrusted. Docker reduces risk but is not a hardened VM boundary. Use a dedicated, updated host for hostile inputs. Runtime networking is disabled by default; the runner never receives GitHub or provider tokens and never mounts the Docker socket, home, SSH data, credential stores, or browser profile.

GitHub import is read-only. Contribution preparation remains state `prepared`; version 1 exposes no remote mutation endpoint. See [GitHub integration](docs/github-integration.md) and [security policy](SECURITY.md).

## Benchmark discipline

HarnessForge pins task, repository, harness, evaluator, environment, and randomization inputs. Development results are for iteration; holdout results remain separate. Required tests and policy gates cannot be overridden by a composite or qualitative judge. Reports include raw runs, sample size, failure taxonomy, infrastructure exclusions, and caveats. Tiny samples are labeled rather than decorated with unjustified statistics.

The checked-in public catalog contains 10 development tasks, 3 sealed holdout tasks, and 3 controlled harness configurations sourced from a pinned SWE-bench Lite revision. These suites are prepared but unexecuted in this environment; see [the benchmark catalog](benchmarks/README.md).

## Project status

HarnessForge is pre-1.0. The deterministic local workflow, live GitHub read adapter, Docker-backed imported-run path, experiments, API, optional OpenAI Responses adapter, and operational UI are implemented. Docker daemon execution, public multi-repository benchmark results, and paid-provider smoke evidence remain environment-gated and are not represented as completed.

See [CONTRIBUTING.md](CONTRIBUTING.md), [CHANGELOG.md](CHANGELOG.md), and [release checklist](docs/release-checklist.md). Licensed under [Apache-2.0](LICENSE).
