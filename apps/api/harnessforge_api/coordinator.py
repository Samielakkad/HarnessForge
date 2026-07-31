from __future__ import annotations

import asyncio
import json
import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from harnessforge_domain import (
    HarnessConfig,
    Redactor,
    RunEventType,
    RunState,
    TaskManifest,
    parse_task_manifest,
)
from harnessforge_domain.tools import ToolRegistry
from harnessforge_evaluators import EvaluationEvidence, MechanicalEvaluator, TestOutcome
from harnessforge_providers import AgentLoop, Provider, ScriptedFakeProvider
from harnessforge_runner import (
    BoundedProcessRunner,
    ContentAddressedArtifactStore,
    DockerPolicy,
    DockerProcessRunner,
    DockerRuntime,
    RepositoryTools,
    WorkspaceManager,
)

from .demo import scripted_events
from .schemas import HarnessCreateRequest
from .store import Store, redact_payload


class RunCoordinator:
    def __init__(
        self,
        *,
        store: Store,
        artifact_store: ContentAddressedArtifactStore,
        workspace_manager: WorkspaceManager,
        project_root: Path,
        redactor: Redactor,
    ) -> None:
        self.store = store
        self.artifact_store = artifact_store
        self.workspace_manager = workspace_manager
        self.project_root = project_root.resolve()
        self.redactor = redactor
        self.docker = DockerRuntime(workspace_manager.root)
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._lock = asyncio.Lock()

    async def start(self, run_id: str) -> None:
        async with self._lock:
            run = self.store.get_run(run_id)
            if run is None:
                raise KeyError(run_id)
            if run.state != RunState.CREATED:
                if run_id in self._tasks:
                    return
                raise ValueError(f"run in state {run.state.value!r} cannot start")
            self._tasks[run_id] = asyncio.create_task(self._execute(run_id), name=f"run:{run_id}")

    async def wait(self, run_id: str) -> None:
        task = self._tasks.get(run_id)
        if task is not None:
            await asyncio.shield(task)

    async def cancel(self, run_id: str) -> None:
        async with self._lock:
            task = self._tasks.get(run_id)
            run = self.store.get_run(run_id)
            if run is None:
                raise KeyError(run_id)
            if run.state.is_terminal:
                return
            self.store.transition(run_id, RunState.CANCELLING)
            if task is not None:
                task.cancel()
        if task is not None:
            await asyncio.gather(task, return_exceptions=True)

    async def shutdown(self) -> None:
        tasks = [task for task in self._tasks.values() if not task.done()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _execute(self, run_id: str) -> None:
        workspace: Path | None = None
        try:
            task_record = self.store.get_task(self._task_key_for_run(run_id))
            run = self.store.get_run(run_id)
            if task_record is None or run is None:
                raise RuntimeError("run references missing task")
            harness_record = self.store.get_harness(run.harness_config_id)
            if harness_record is None:
                raise RuntimeError("run references missing harness")
            manifest = parse_task_manifest(task_record.manifest_json)
            harness = _harness_from_json(harness_record.config_json)

            self.store.transition(run_id, RunState.PREPARING)
            workspace = self.workspace_manager.create(run_id)
            process_runner = None
            provider: Provider
            if manifest.id == "parser-regression":
                await self._materialize_fixture(workspace, manifest)
                provider = ScriptedFakeProvider(scripted_events())
            else:
                health = await self.docker.health()
                if not health.available:
                    raise RuntimeError("Docker daemon is required for imported repository runs")
                await self._materialize_github_repository(workspace, manifest)
                policy = _docker_policy(manifest)
                fingerprint = await self.docker.inspect_image(manifest.environment.image)
                self.store.append_event(
                    run_id,
                    RunEventType.COMMAND,
                    {
                        "runtime": "docker",
                        "runtime_version": health.version,
                        "image": fingerprint.reference,
                        "image_digest": fingerprint.digest,
                        "platform": fingerprint.platform,
                        "network_during_agent": False,
                        "resource_policy": {
                            "cpu_limit": policy.cpu_limit,
                            "memory_mb": policy.memory_mb,
                            "pid_limit": policy.pid_limit,
                            "disk_mb": policy.disk_mb,
                            "timeout_seconds": policy.timeout_seconds,
                            "output_limit_bytes": policy.output_limit_bytes,
                        },
                    },
                )
                if manifest.environment.setup_command:
                    setup = await self.docker.execute(
                        container_name=f"hf-{run_id[:12]}-setup",
                        image=manifest.environment.image,
                        workspace=workspace,
                        command=manifest.environment.setup_command,
                        policy=DockerPolicy(
                            cpu_limit=policy.cpu_limit,
                            memory_mb=policy.memory_mb,
                            pid_limit=policy.pid_limit,
                            timeout_seconds=policy.timeout_seconds,
                            output_limit_bytes=policy.output_limit_bytes,
                            disk_mb=policy.disk_mb,
                            network_enabled=manifest.environment.network_during_setup,
                        ),
                    )
                    self._append_process_event(run_id, "dependency_setup", setup.process)
                    if setup.process.exit_code != 0:
                        raise RuntimeError("dependency setup failed inside the Docker sandbox")
                process_runner = DockerProcessRunner(
                    self.docker,
                    workspace=workspace,
                    image=manifest.environment.image,
                    policy=policy,
                    run_id=run_id,
                )
                provider = _configured_provider(harness)
            self.store.transition(run_id, RunState.READY)
            self.store.transition(run_id, RunState.RUNNING)

            repository_tools = RepositoryTools(
                workspace=workspace,
                workspace_manager=self.workspace_manager,
                execution=manifest.execution,
                constraints=manifest.constraints,
                process_runner=process_runner,
            )

            async def emit(event_type: RunEventType, payload: Mapping[str, Any]) -> None:
                encoded = json.dumps(dict(payload), sort_keys=True, default=str)
                result = self.redactor.redact(encoded)
                self.store.append_event(
                    run_id,
                    event_type,
                    redact_payload(payload, result.text),
                    redaction_applied=result.applied,
                    redaction_rules=result.rules,
                )

            outcome = await AgentLoop(
                provider=provider,
                registry=ToolRegistry(repository_tools.definitions()),
                harness=harness,
                emit=emit,
            ).run(manifest.task.statement)

            self.store.transition(run_id, RunState.EVALUATING)
            diff = repository_tools.last_diff
            artifact = self.artifact_store.put(
                diff.encode(),
                media_type="text/x-diff",
                source="final_patch",
                run_id=run_id,
                event_sequence=self.store.get_run(run_id).last_event_sequence,  # type: ignore[union-attr]
            )
            self.store.put_artifact(artifact)
            self.store.append_event(
                run_id,
                RunEventType.ARTIFACT,
                {
                    "artifact_id": artifact.id,
                    "sha256": artifact.sha256,
                    "size_bytes": artifact.size_bytes,
                    "media_type": artifact.media_type,
                    "source": "final_patch",
                },
                artifact_ids=(artifact.id,),
            )

            test_result = repository_tools.last_test_result
            required_test = TestOutcome(
                manifest.evaluation.required_tests[0]
                if manifest.evaluation.required_tests
                else "declared-tests",
                bool(test_result and test_result.ok),
                test_result.duration_ms if test_result else 0,
            )
            changed_files = _changed_files(diff)
            forbidden = tuple(
                path
                for path in changed_files
                if any(_within(path, denied) for denied in manifest.constraints.forbidden_paths)
            )
            insertions, deletions = _diff_size(diff)
            evaluation = MechanicalEvaluator().evaluate(
                run_id,
                EvaluationEvidence(
                    setup_succeeded=True,
                    required_tests=(required_test,),
                    regression_tests=(required_test,),
                    patch_applies=bool(diff),
                    changed_files=changed_files,
                    forbidden_files=forbidden,
                    insertions=insertions,
                    deletions=deletions,
                    duration_ms=(test_result.duration_ms if test_result else 0),
                    timed_out=bool(test_result and test_result.timed_out),
                    tool_calls=outcome.tool_calls,
                    command_failures=outcome.command_failures,
                    retries=0,
                    interventions=0,
                    policy_violations=(
                        ("agent_policy_rejection",) if outcome.policy_violations else ()
                    ),
                    completion_contract_valid=outcome.completion is not None,
                ),
            )
            self.store.put_evaluation(evaluation)
            self.store.append_event(
                run_id,
                RunEventType.EVALUATOR_RESULT,
                {
                    "evaluation_id": evaluation.id,
                    "passed": evaluation.passed,
                    "gates": [
                        {"name": gate.name, "passed": gate.passed, "detail": gate.detail}
                        for gate in evaluation.gates
                    ],
                    "failure_categories": [
                        category.value for category in evaluation.failure_categories
                    ],
                },
            )
            target = (
                RunState.COMPLETED
                if outcome.completed and evaluation.passed
                else RunState.POLICY_BLOCKED
                if outcome.policy_violations
                else RunState.FAILED
            )
            self.store.transition(run_id, target, outcome.termination_reason)
        except asyncio.CancelledError:
            current = self.store.get_run(run_id)
            if current is not None and not current.state.is_terminal:
                if current.state != RunState.CANCELLING:
                    self.store.transition(run_id, RunState.CANCELLING)
                self.store.transition(run_id, RunState.CANCELLED, "user requested cancellation")
            raise
        except Exception as exc:
            self.store.append_event(
                run_id,
                RunEventType.WARNING,
                {"error": type(exc).__name__, "detail": str(exc)},
            )
            current = self.store.get_run(run_id)
            if current is not None and not current.state.is_terminal:
                self.store.transition(run_id, RunState.FAILED, str(exc))
        finally:
            if workspace is not None:
                try:
                    self.workspace_manager.cleanup(workspace)
                    self.store.append_event(
                        run_id,
                        RunEventType.CLEANUP,
                        {"workspace_removed": True},
                    )
                except Exception as cleanup_error:
                    self.store.append_event(
                        run_id,
                        RunEventType.WARNING,
                        {"cleanup_error": str(cleanup_error)},
                    )
            self._tasks.pop(run_id, None)

    def _task_key_for_run(self, run_id: str) -> str:
        run = self.store.get_run(run_id)
        if run is None:
            raise KeyError(run_id)
        return f"{run.task_manifest_id}:{run.task_revision}"

    async def _materialize_fixture(self, workspace: Path, manifest: TaskManifest) -> None:
        source = self.project_root / "benchmarks" / "fixtures" / "parser-regression"
        await asyncio.to_thread(shutil.copytree, source, workspace, dirs_exist_ok=True)
        environment = {
            "GIT_AUTHOR_NAME": "HarnessForge",
            "GIT_AUTHOR_EMAIL": "fixture@harnessforge.invalid",
            "GIT_AUTHOR_DATE": "2025-01-01T00:00:00Z",
            "GIT_COMMITTER_NAME": "HarnessForge",
            "GIT_COMMITTER_EMAIL": "fixture@harnessforge.invalid",
            "GIT_COMMITTER_DATE": "2025-01-01T00:00:00Z",
        }
        runner = BoundedProcessRunner()
        commands = (
            ("git", "init", "--quiet", "--initial-branch=main"),
            ("git", "config", "core.autocrlf", "false"),
            ("git", "add", "."),
            ("git", "commit", "--quiet", "-m", "fixture: parser regression"),
        )
        for command in commands:
            result = await runner.run(
                command,
                cwd=workspace,
                timeout_seconds=30,
                output_limit_bytes=100_000,
                environment=environment,
            )
            if result.exit_code != 0:
                raise RuntimeError(result.stderr or f"failed to execute {' '.join(command)}")
        revision = await runner.run(
            ("git", "rev-parse", "HEAD"),
            cwd=workspace,
            timeout_seconds=10,
            output_limit_bytes=10_000,
        )
        if revision.stdout.strip() != manifest.repository.base_commit:
            raise RuntimeError(
                "fixture commit does not match manifest: "
                f"expected {manifest.repository.base_commit}, got {revision.stdout.strip()}"
            )

    async def _materialize_github_repository(
        self, workspace: Path, manifest: TaskManifest
    ) -> None:
        from harnessforge_github import parse_github_url

        resource = parse_github_url(manifest.repository.url)
        repository_url = f"https://github.com/{resource.owner}/{resource.repository}.git"
        runner = BoundedProcessRunner()
        commands = (
            (
                "git",
                "-c",
                "protocol.file.allow=never",
                "clone",
                "--filter=blob:none",
                "--no-checkout",
                repository_url,
                ".",
            ),
            ("git", "fetch", "--depth=1", "origin", manifest.repository.base_commit),
            ("git", "-c", "core.autocrlf=false", "checkout", "--detach", manifest.repository.base_commit),
        )
        for command in commands:
            result = await runner.run(
                command,
                cwd=workspace,
                timeout_seconds=min(manifest.execution.timeout_seconds, 300),
                output_limit_bytes=manifest.execution.output_limit_bytes,
                environment={"GIT_TERMINAL_PROMPT": "0"},
            )
            if result.exit_code != 0:
                raise RuntimeError("failed to materialize the pinned GitHub repository")
        revision = await runner.run(
            ("git", "rev-parse", "HEAD"),
            cwd=workspace,
            timeout_seconds=10,
            output_limit_bytes=10_000,
        )
        if revision.stdout.strip() != manifest.repository.base_commit:
            raise RuntimeError("materialized repository does not match the pinned commit")

    def _append_process_event(self, run_id: str, phase: str, result: object) -> None:
        from harnessforge_runner import ProcessResult

        assert isinstance(result, ProcessResult)
        payload = {
            "phase": phase,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "exit_code": result.exit_code,
            "duration_ms": result.duration_ms,
            "timed_out": result.timed_out,
            "truncated": result.truncated,
        }
        encoded = json.dumps(payload, sort_keys=True)
        redacted = self.redactor.redact(encoded)
        self.store.append_event(
            run_id,
            RunEventType.COMMAND,
            redact_payload(payload, redacted.text),
            redaction_applied=redacted.applied,
            redaction_rules=redacted.rules,
        )


def _harness_from_json(raw: dict[str, Any]) -> HarnessConfig:
    return HarnessCreateRequest.model_validate(raw).to_domain()


def _docker_policy(manifest: TaskManifest) -> DockerPolicy:
    execution = manifest.execution
    return DockerPolicy(
        cpu_limit=execution.cpu_limit,
        memory_mb=execution.memory_mb,
        pid_limit=execution.pid_limit,
        timeout_seconds=execution.timeout_seconds,
        output_limit_bytes=execution.output_limit_bytes,
        disk_mb=execution.disk_mb,
        network_enabled=False,
    )


def _configured_provider(harness: HarnessConfig) -> Provider:
    if harness.provider_label != "openai":
        raise RuntimeError(
            "imported repository runs require an explicitly configured supported provider"
        )
    from harnessforge_providers import OpenAIResponsesProvider

    return OpenAIResponsesProvider.from_env()


def _changed_files(diff: str) -> tuple[str, ...]:
    files: list[str] = []
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            files.append(line[6:])
    return tuple(dict.fromkeys(files))


def _diff_size(diff: str) -> tuple[int, int]:
    insertions = sum(1 for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++"))
    deletions = sum(1 for line in diff.splitlines() if line.startswith("-") and not line.startswith("---"))
    return insertions, deletions


def _within(candidate: str, configured: str) -> bool:
    return candidate == configured or candidate.startswith(configured.rstrip("/") + "/")
