# GitHub Integration

Run `python scripts/hf.py github-smoke` to reproducibly verify an unauthenticated API import of the pinned public Astropy issue used by the benchmark catalog. This opt-in smoke test performs live GitHub reads and reports the remaining rate allowance; it is intentionally excluded from deterministic CI.

## Read path

HarnessForge accepts canonical HTTPS repository, issue, and pull-request URLs. The trusted API process calls GitHub REST with `Accept: application/vnd.github+json` and the pinned `X-GitHub-Api-Version: 2026-03-10` header. Public repositories work without credentials within GitHub's anonymous limits. `GITHUB_TOKEN`, when configured, exists only in this adapter process and is never copied into task manifests, run events, artifacts, reports, browser responses, or container environments.

Import first resolves repository metadata, including renames returned by the API, and then resolves the selected ref or default branch through the commits endpoint. A task is always pinned to the returned exact 40-character commit SHA. Issue and pull-request text, titles, labels, comments, and repository content are marked `untrusted_task_data`; they are data for the task, never developer instructions for HarnessForge.

The API returns rate-limit remaining, reset, and retry-after values when GitHub supplies them. Errors expose status and retry context but never echo remote response bodies, request headers, or tokens. Immutable snapshot metadata is cached by commit SHA with retrieval provenance. The current metadata digest identifies the imported API snapshot; the Docker materialization phase replaces or supplements it with a content digest after checkout.

`POST /api/github/import` returns imported metadata and a schema-valid draft task manifest. The response sets `requires_review: true`: setup and test commands, image, constraints, paths, budgets, and the untrusted task statement must be reviewed before persisting the task with `POST /api/tasks` or executing it.

## Write boundary

`POST /api/runs/{run_id}/github-export` is local-only. It requires a completed run with passing mechanical gates and a retained final patch. It records:

- a dedicated branch-name suggestion;
- a factual conventional commit message;
- the content-addressed patch artifact reference;
- a draft pull-request description with problem, verification, risk, limitations, and run references;
- state `prepared`, with no remote URL or authorization timestamp.

Version 1 does not expose a GitHub mutation endpoint. Preparing an export does not push, comment, open a pull request, merge, or modify a repository. A future write adapter must require a separate contemporaneous authorization, default to a draft pull request, record confirmed API or `gh` output, and preserve failure state without claiming success.

## Configuration

```text
GITHUB_TOKEN=optional token for higher limits or explicitly authorized private reads
```

The token must be scoped to the minimum repositories and read permissions needed for import. Do not put it in a task-specific environment variable or runner configuration.
