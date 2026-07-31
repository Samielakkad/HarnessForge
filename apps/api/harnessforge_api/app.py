from __future__ import annotations

import asyncio
import json
import re
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from harnessforge_domain import (
    Experiment,
    ExperimentDecision,
    ExperimentStatus,
    GitHubExport,
    ManifestValidationError,
    Redactor,
    RepositorySnapshot,
    RunState,
    new_id,
    parse_task_manifest,
)
from harnessforge_github import GitHubApiError, GitHubClient
from harnessforge_runner import ContentAddressedArtifactStore, WorkspaceManager

from .config import Settings
from .coordinator import RunCoordinator
from .db import HarnessRecord, TaskRecord
from .demo import seed_demo
from .experiments import execute_experiment, experiment_report, report_markdown
from .schemas import (
    DemoResponse,
    EvaluationResponse,
    EventResponse,
    ExperimentCreateRequest,
    ExperimentDecisionRequest,
    ExperimentResponse,
    GitHubExportResponse,
    GitHubImportRequest,
    GitHubImportResponse,
    HarnessCreateRequest,
    HarnessResponse,
    HealthComponent,
    HealthResponse,
    RepositorySnapshotResponse,
    RunCreateRequest,
    RunResponse,
    TaskCreateRequest,
    TaskResponse,
)
from .store import Store


def create_app(settings: Settings | None = None) -> FastAPI:
    configured = settings or Settings()
    project_root = configured.project_root.resolve()
    artifact_root = _under_project(project_root, configured.artifact_root)
    workspace_root = _under_project(project_root, configured.workspace_root)
    store = Store(configured.database_url)
    artifact_store = ContentAddressedArtifactStore(artifact_root)
    coordinator = RunCoordinator(
        store=store,
        artifact_store=artifact_store,
        workspace_manager=WorkspaceManager(workspace_root),
        project_root=project_root,
        redactor=Redactor(literals=configured.literal_secrets),
    )
    experiment_tasks: set[asyncio.Task[None]] = set()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        del application
        store.initialize()
        store.recover_orphans()
        yield
        for task in experiment_tasks:
            task.cancel()
        if experiment_tasks:
            await asyncio.gather(*experiment_tasks, return_exceptions=True)
        await coordinator.shutdown()

    app = FastAPI(
        title="HarnessForge API",
        version="0.1.0",
        description="Local-first coding-agent harness evaluation and evidence API",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "Last-Event-ID"],
    )
    app.state.settings = configured
    app.state.store = store
    app.state.coordinator = coordinator
    app.state.artifact_store = artifact_store

    @app.post("/api/github/import", response_model=GitHubImportResponse, tags=["github"])
    async def import_github_task(request: GitHubImportRequest) -> GitHubImportResponse:
        try:
            async with GitHubClient(token=configured.github_token) as github:
                imported = await github.import_task(request.url, ref=request.ref)
        except (GitHubApiError, ValueError) as exc:
            status_code = 502
            detail: dict[str, object] = {"message": str(exc)}
            if isinstance(exc, GitHubApiError):
                if exc.status_code == 404:
                    status_code = 404
                elif exc.status_code in {401, 403}:
                    status_code = 429 if exc.rate_remaining == 0 else 403
                detail.update(
                    {
                        "github_status": exc.status_code,
                        "rate_remaining": exc.rate_remaining,
                        "rate_reset_at": exc.rate_reset_at.isoformat() if exc.rate_reset_at else None,
                        "retry_after_seconds": exc.retry_after_seconds,
                    }
                )
            raise HTTPException(status_code=status_code, detail=detail) from exc

        snapshot = store.put_repository_snapshot(
            RepositorySnapshot(
                id=new_id(),
                owner=imported.owner,
                name=imported.repository,
                canonical_url=imported.canonical_repository_url,
                base_commit=imported.base_commit,
                default_branch=imported.default_branch,
                retrieved_at=imported.retrieved_at,
                local_snapshot_sha256=imported.metadata_sha256,
                source_provenance=imported.provenance,
            )
        )
        manifest_raw = _github_manifest(request, imported)
        try:
            manifest = parse_task_manifest(manifest_raw)
        except ManifestValidationError as exc:
            raise HTTPException(status_code=422, detail=list(exc.errors)) from exc
        return GitHubImportResponse(
            snapshot=RepositorySnapshotResponse.from_domain(snapshot),
            resource_type=imported.resource_type.value,
            source_url=imported.canonical_resource_url,
            issue_number=imported.number,
            title=imported.title,
            body=imported.body,
            labels=list(imported.labels),
            manifest=manifest_raw,
            manifest_revision=manifest.revision_sha256,
            rate_remaining=imported.rate_limit.remaining,
            rate_reset_at=imported.rate_limit.reset_at,
            retry_after_seconds=imported.rate_limit.retry_after_seconds,
        )

    @app.get(
        "/api/repository-snapshots",
        response_model=list[RepositorySnapshotResponse],
        tags=["github"],
    )
    async def list_repository_snapshots() -> list[RepositorySnapshotResponse]:
        return [
            RepositorySnapshotResponse.from_domain(snapshot)
            for snapshot in store.list_repository_snapshots()
        ]

    @app.get("/api/health", response_model=HealthResponse, tags=["system"])
    async def health() -> HealthResponse:
        database_ok = store.ping()
        docker_path = shutil.which("docker")
        docker_ok = docker_path is not None
        artifact_ok = artifact_root.is_dir()
        degraded = not database_ok or not artifact_ok or not docker_ok
        return HealthResponse(
            status="degraded" if degraded else "ok",
            version="0.1.0",
            database=HealthComponent(
                status="ok" if database_ok else "unavailable",
                detail="SQLite connection healthy" if database_ok else "database query failed",
            ),
            artifact_store=HealthComponent(
                status="ok" if artifact_ok else "unavailable",
                detail=str(artifact_root),
            ),
            docker=HealthComponent(
                status="ok" if docker_ok else "unavailable",
                detail=docker_path or "docker executable not found on PATH",
            ),
            github=HealthComponent(
                status="ok" if configured.github_token else "degraded",
                detail=(
                    "optional token configured in trusted API process"
                    if configured.github_token
                    else "public unauthenticated reads only"
                ),
            ),
            provider=HealthComponent(status="ok", detail="deterministic fake provider available"),
        )

    @app.post("/api/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED, tags=["tasks"])
    async def create_task(request: TaskCreateRequest) -> TaskResponse:
        try:
            manifest = parse_task_manifest(request.manifest)
        except ManifestValidationError as exc:
            raise HTTPException(status_code=422, detail=list(exc.errors)) from exc
        return _task_response(store.put_task(manifest, request.manifest))

    @app.get("/api/tasks", response_model=list[TaskResponse], tags=["tasks"])
    async def list_tasks() -> list[TaskResponse]:
        return [_task_response(record) for record in store.list_tasks()]

    @app.post(
        "/api/harnesses",
        response_model=HarnessResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["harnesses"],
    )
    async def create_harness(request: HarnessCreateRequest) -> HarnessResponse:
        try:
            record = store.put_harness(request.to_domain(), request.model_dump(mode="json"))
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return _harness_response(record)

    @app.get("/api/harnesses", response_model=list[HarnessResponse], tags=["harnesses"])
    async def list_harnesses() -> list[HarnessResponse]:
        return [_harness_response(record) for record in store.list_harnesses()]

    @app.post("/api/runs", response_model=RunResponse, status_code=status.HTTP_201_CREATED, tags=["runs"])
    async def create_run(request: RunCreateRequest) -> RunResponse:
        task = store.get_task(request.task_key)
        if task is None:
            raise HTTPException(status_code=404, detail="task not found")
        harness = store.get_harness(request.harness_config_id)
        if harness is None:
            raise HTTPException(status_code=404, detail="harness not found")
        return RunResponse.from_domain(store.create_run(task, harness))

    @app.get("/api/runs", response_model=list[RunResponse], tags=["runs"])
    async def list_runs(limit: int = Query(default=100, ge=1, le=1000)) -> list[RunResponse]:
        return [RunResponse.from_domain(run) for run in store.list_runs(limit)]

    @app.get("/api/runs/{run_id}", response_model=RunResponse, tags=["runs"])
    async def get_run(run_id: str) -> RunResponse:
        run = store.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="run not found")
        return RunResponse.from_domain(run)

    @app.post("/api/runs/{run_id}/execute", response_model=RunResponse, status_code=202, tags=["runs"])
    async def execute_run(run_id: str, wait: bool = False) -> RunResponse:
        try:
            await coordinator.start(run_id)
            if wait:
                await coordinator.wait(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="run not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        run = store.get_run(run_id)
        assert run is not None
        return RunResponse.from_domain(run)

    @app.post("/api/runs/{run_id}/cancel", response_model=RunResponse, tags=["runs"])
    async def cancel_run(run_id: str) -> RunResponse:
        try:
            await coordinator.cancel(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="run not found") from exc
        run = store.get_run(run_id)
        assert run is not None
        return RunResponse.from_domain(run)

    @app.get("/api/runs/{run_id}/events", response_model=list[EventResponse], tags=["runs"])
    async def list_events(run_id: str, after: int = Query(default=0, ge=0)) -> list[EventResponse]:
        if store.get_run(run_id) is None:
            raise HTTPException(status_code=404, detail="run not found")
        return [EventResponse.from_domain(event) for event in store.list_events(run_id, after)]

    @app.get("/api/runs/{run_id}/events/stream", tags=["runs"])
    async def stream_events(
        run_id: str,
        last_event_id: int | None = Header(default=None, alias="Last-Event-ID"),
        after: int = Query(default=0, ge=0),
    ) -> StreamingResponse:
        if store.get_run(run_id) is None:
            raise HTTPException(status_code=404, detail="run not found")
        cursor = max(after, last_event_id or 0)

        async def generate() -> AsyncIterator[str]:
            nonlocal cursor
            while True:
                events = store.list_events(run_id, cursor)
                for event in events:
                    cursor = event.sequence
                    data = EventResponse.from_domain(event).model_dump_json()
                    yield f"id: {event.sequence}\nevent: {event.type.value}\ndata: {data}\n\n"
                run = store.get_run(run_id)
                if run is None or (run.state.is_terminal and cursor >= run.last_event_sequence):
                    break
                yield ": heartbeat\n\n"
                await asyncio.sleep(0.25)

        return StreamingResponse(generate(), media_type="text/event-stream")

    @app.get("/api/runs/{run_id}/evaluation", response_model=EvaluationResponse, tags=["runs"])
    async def get_evaluation(run_id: str) -> EvaluationResponse:
        evaluation = store.get_evaluation(run_id)
        if evaluation is None:
            raise HTTPException(status_code=404, detail="evaluation not found")
        return EvaluationResponse.from_domain(evaluation)

    @app.post(
        "/api/experiments",
        response_model=ExperimentResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["experiments"],
    )
    async def create_experiment(request: ExperimentCreateRequest) -> ExperimentResponse:
        harness_ids = [request.baseline_harness_id, *request.variant_harness_ids]
        if len(harness_ids) != len(set(harness_ids)):
            raise HTTPException(status_code=422, detail="baseline and variant harness ids must be unique")
        missing_harnesses = [item for item in harness_ids if store.get_harness(item) is None]
        missing_tasks = [item for item in request.task_keys if store.get_task(item) is None]
        if missing_harnesses or missing_tasks:
            raise HTTPException(
                status_code=422,
                detail={"missing_harnesses": missing_harnesses, "missing_tasks": missing_tasks},
            )
        experiment = Experiment(
            id=new_id(),
            hypothesis=request.hypothesis,
            baseline_harness_id=request.baseline_harness_id,
            variant_harness_ids=tuple(request.variant_harness_ids),
            task_manifest_ids=tuple(request.task_keys),
            repeat_count=request.repeat_count,
            random_seed=request.random_seed,
            development_set=request.development_set,
        )
        return ExperimentResponse.from_domain(
            store.put_experiment(experiment, tuple(request.task_keys))
        )

    @app.get("/api/experiments", response_model=list[ExperimentResponse], tags=["experiments"])
    async def list_experiments() -> list[ExperimentResponse]:
        return [ExperimentResponse.from_domain(item) for item in store.list_experiments()]

    @app.get(
        "/api/experiments/{experiment_id}",
        response_model=ExperimentResponse,
        tags=["experiments"],
    )
    async def get_experiment(experiment_id: str) -> ExperimentResponse:
        experiment = store.get_experiment(experiment_id)
        if experiment is None:
            raise HTTPException(status_code=404, detail="experiment not found")
        return ExperimentResponse.from_domain(experiment)

    @app.post(
        "/api/experiments/{experiment_id}/execute",
        response_model=ExperimentResponse,
        status_code=status.HTTP_202_ACCEPTED,
        tags=["experiments"],
    )
    async def start_experiment(experiment_id: str, wait: bool = False) -> ExperimentResponse:
        experiment = store.get_experiment(experiment_id)
        if experiment is None:
            raise HTTPException(status_code=404, detail="experiment not found")
        if experiment.status != ExperimentStatus.DRAFT:
            raise HTTPException(status_code=409, detail="only draft experiments can execute")
        queued = store.update_experiment(experiment_id, status=ExperimentStatus.QUEUED)
        if wait:
            await execute_experiment(experiment_id, store=store, coordinator=coordinator)
        else:
            task = asyncio.create_task(
                execute_experiment(experiment_id, store=store, coordinator=coordinator),
                name=f"experiment:{experiment_id}",
            )
            experiment_tasks.add(task)
            task.add_done_callback(experiment_tasks.discard)
        refreshed = store.get_experiment(experiment_id)
        return ExperimentResponse.from_domain(refreshed or queued)

    @app.post(
        "/api/experiments/{experiment_id}/decision",
        response_model=ExperimentResponse,
        tags=["experiments"],
    )
    async def decide_experiment(
        experiment_id: str,
        request: ExperimentDecisionRequest,
    ) -> ExperimentResponse:
        experiment = store.get_experiment(experiment_id)
        if experiment is None:
            raise HTTPException(status_code=404, detail="experiment not found")
        if experiment.status != ExperimentStatus.COMPLETED:
            raise HTTPException(status_code=409, detail="only completed experiments can be decided")
        updated = store.update_experiment(
            experiment_id,
            status=experiment.status,
            decision=ExperimentDecision(request.decision),
        )
        return ExperimentResponse.from_domain(updated)

    @app.get("/api/experiments/{experiment_id}/report.json", tags=["experiments"])
    async def experiment_json_report(experiment_id: str) -> Response:
        try:
            report = experiment_report(experiment_id, store)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="experiment not found") from exc
        return Response(
            content=json.dumps(report, sort_keys=True, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{experiment_id}.json"'},
        )

    @app.get("/api/experiments/{experiment_id}/report.md", tags=["experiments"])
    async def experiment_markdown_report(experiment_id: str) -> Response:
        try:
            report = experiment_report(experiment_id, store)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="experiment not found") from exc
        return Response(
            content=report_markdown(report),
            media_type="text/markdown",
            headers={"Content-Disposition": f'attachment; filename="{experiment_id}.md"'},
        )

    @app.get("/api/artifacts/{artifact_id}", tags=["artifacts"])
    async def download_artifact(artifact_id: str) -> Response:
        artifact = store.get_artifact(artifact_id)
        if artifact is None:
            raise HTTPException(status_code=404, detail="artifact not found")
        content = artifact_store.read(artifact)
        return Response(
            content=content,
            media_type=artifact.media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{artifact.sha256}.artifact"',
                "Digest": f"sha-256={artifact.sha256}",
            },
        )

    @app.post(
        "/api/runs/{run_id}/github-export",
        response_model=GitHubExportResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["github"],
    )
    async def prepare_github_export(run_id: str) -> GitHubExportResponse:
        run = store.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="run not found")
        evaluation = store.get_evaluation(run_id)
        if run.state != RunState.COMPLETED or evaluation is None or not evaluation.passed:
            raise HTTPException(status_code=409, detail="only a successfully evaluated run can be exported")
        patch = store.find_run_artifact(run_id, "final_patch")
        if patch is None:
            raise HTTPException(status_code=409, detail="final patch artifact not found")
        task = store.get_task(f"{run.task_manifest_id}:{run.task_revision}")
        if task is None:
            raise HTTPException(status_code=409, detail="run task metadata not found")
        manifest = parse_task_manifest(task.manifest_json)
        branch_suffix = re.sub(r"[^a-z0-9-]+", "-", manifest.id.lower()).strip("-")
        branch_name = f"harnessforge/{branch_suffix}-{run.id[:8]}"
        commit_message = f"fix: {manifest.title}"[:500]
        body = _pull_request_body(manifest.title, manifest.task.statement, run_id, evaluation)
        export = store.put_github_export(
            GitHubExport(
                id=new_id(),
                run_id=run_id,
                branch_name=branch_name,
                patch_artifact_id=patch.id,
                commit_message=commit_message,
                pull_request_body=body,
            )
        )
        return GitHubExportResponse.from_domain(export)

    @app.get(
        "/api/github-exports/{export_id}",
        response_model=GitHubExportResponse,
        tags=["github"],
    )
    async def get_github_export(export_id: str) -> GitHubExportResponse:
        export = store.get_github_export(export_id)
        if export is None:
            raise HTTPException(status_code=404, detail="GitHub export not found")
        return GitHubExportResponse.from_domain(export)

    @app.post("/api/demo/seed", response_model=DemoResponse, tags=["demo"])
    async def seed() -> DemoResponse:
        task, harness = seed_demo(store, project_root)
        return DemoResponse(task=_task_response(task), harness=_harness_response(harness))

    @app.post("/api/demo/run", response_model=DemoResponse, tags=["demo"])
    async def run_demo(wait: bool = True) -> DemoResponse:
        task, harness = seed_demo(store, project_root)
        run = store.create_run(task, harness)
        await coordinator.start(run.id)
        if wait:
            await coordinator.wait(run.id)
        refreshed = store.get_run(run.id)
        assert refreshed is not None
        return DemoResponse(
            task=_task_response(task),
            harness=_harness_response(harness),
            run=RunResponse.from_domain(refreshed),
        )

    return app


def _under_project(project_root: Path, configured: Path) -> Path:
    return configured.resolve() if configured.is_absolute() else (project_root / configured).resolve()


def _task_response(record: TaskRecord) -> TaskResponse:
    return TaskResponse(
        key=record.key,
        id=record.manifest_id,
        revision=record.revision,
        title=record.title,
        manifest=record.manifest_json,
        created_at=record.created_at,
    )


def _harness_response(record: HarnessRecord) -> HarnessResponse:
    return HarnessResponse(
        id=record.id,
        version=record.version,
        name=record.name,
        config=record.config_json,
        created_at=record.created_at,
    )


def _github_manifest(request: GitHubImportRequest, imported: object) -> dict[str, object]:
    from harnessforge_github import ImportedGitHubTask

    assert isinstance(imported, ImportedGitHubTask)
    generated_id = re.sub(
        r"[^a-z0-9._-]+",
        "-",
        f"{imported.owner}-{imported.repository}-{imported.number or 'repository'}".lower(),
    ).strip("-")[:128]
    return {
        "schema_version": 1,
        "id": request.task_id or generated_id,
        "title": imported.title[:200],
        "repository": {
            "url": imported.canonical_repository_url,
            "base_commit": imported.base_commit,
        },
        "task": {
            "source_issue_url": (
                imported.canonical_resource_url if imported.number is not None else None
            ),
            "statement": imported.body,
        },
        "environment": {
            "image": request.image,
            "setup_command": request.setup_command,
            "network_during_setup": False,
        },
        "execution": {
            "test_command": request.test_command,
            "timeout_seconds": request.timeout_seconds,
            "cpu_limit": request.cpu_limit,
            "memory_mb": request.memory_mb,
            "pid_limit": request.pid_limit,
            "disk_mb": request.disk_mb,
            "output_limit_bytes": request.output_limit_bytes,
        },
        "constraints": {
            "writable_paths": request.writable_paths,
            "forbidden_paths": request.forbidden_paths,
        },
        "evaluation": {
            "required_tests": request.required_tests,
            "regression_command": None,
            "policy_gates": ["forbidden_paths", "required_tests", "patch_applies"],
        },
    }


def _pull_request_body(title: str, statement: str, run_id: str, evaluation: object) -> str:
    from harnessforge_domain import Evaluation

    assert isinstance(evaluation, Evaluation)
    gate_lines = "\n".join(
        f"- {'PASS' if gate.passed else 'FAIL'}: {gate.name} - {gate.detail}"
        for gate in evaluation.gates
    )
    return (
        f"## Problem\n\n{statement}\n\n"
        f"## Implementation\n\nPrepared from the successful HarnessForge run for **{title}**. "
        "Review the attached patch before applying it.\n\n"
        f"## Verification\n\n{gate_lines}\n\n"
        "## Risks and limitations\n\n"
        "This description is generated from recorded mechanical evidence. It does not claim "
        "manual review, remote branch creation, or GitHub publication.\n\n"
        f"## HarnessForge evidence\n\n- Run: `{run_id}`\n- Evaluation: `{evaluation.id}`\n"
    )
