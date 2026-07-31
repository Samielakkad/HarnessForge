from __future__ import annotations

import asyncio
import json
import shlex
import shutil
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from .docker import DockerCommandBuilder, DockerPolicy
from .process import BoundedProcessRunner, ProcessResult


@dataclass(frozen=True, slots=True)
class DockerHealth:
    available: bool
    version: str | None
    detail: str


@dataclass(frozen=True, slots=True)
class DockerImageFingerprint:
    reference: str
    digest: str | None
    platform: str | None


@dataclass(frozen=True, slots=True)
class DockerExecutionResult:
    process: ProcessResult
    container_name: str
    cleanup_succeeded: bool
    disk_limit_exceeded: bool
    policy: DockerPolicy


class DockerRuntime:
    def __init__(
        self,
        workspace_root: Path,
        *,
        process_runner: BoundedProcessRunner | None = None,
    ) -> None:
        self.workspace_root = workspace_root.resolve()
        self.builder = DockerCommandBuilder(self.workspace_root)
        self.process_runner = process_runner or BoundedProcessRunner()

    async def health(self) -> DockerHealth:
        executable = shutil.which("docker")
        if executable is None:
            return DockerHealth(False, None, "docker executable not found on PATH")
        result = await self.process_runner.run(
            (executable, "version", "--format", "{{json .Server.Version}}"),
            cwd=self.workspace_root,
            timeout_seconds=10,
            output_limit_bytes=10_000,
        )
        if result.exit_code != 0:
            return DockerHealth(False, None, result.stderr.strip() or "Docker daemon unavailable")
        try:
            version = json.loads(result.stdout)
        except json.JSONDecodeError:
            version = result.stdout.strip()
        return DockerHealth(True, str(version), "Docker daemon healthy")

    async def inspect_image(self, image: str) -> DockerImageFingerprint:
        result = await self.process_runner.run(
            (
                "docker",
                "image",
                "inspect",
                "--format",
                "{{json .RepoDigests}}|{{.Os}}/{{.Architecture}}",
                image,
            ),
            cwd=self.workspace_root,
            timeout_seconds=30,
            output_limit_bytes=100_000,
        )
        if result.exit_code != 0:
            raise RuntimeError(result.stderr.strip() or f"cannot inspect image {image}")
        digests, _, platform = result.stdout.strip().partition("|")
        try:
            values = json.loads(digests)
            digest = values[0] if isinstance(values, list) and values else None
        except json.JSONDecodeError:
            digest = None
        return DockerImageFingerprint(image, digest, platform or None)

    async def execute(
        self,
        *,
        container_name: str,
        image: str,
        workspace: Path,
        command: str,
        policy: DockerPolicy,
        approved_environment: dict[str, str] | None = None,
    ) -> DockerExecutionResult:
        arguments = self.builder.run_command(
            container_name=container_name,
            image=image,
            workspace=workspace,
            command=command,
            policy=policy,
            approved_environment=approved_environment,
        )
        execution = asyncio.create_task(
            self.process_runner.run(
                arguments,
                cwd=self.workspace_root,
                timeout_seconds=policy.timeout_seconds,
                output_limit_bytes=policy.output_limit_bytes,
            )
        )
        disk_watch = asyncio.create_task(
            _wait_for_disk_limit(workspace, policy.disk_mb * 1024 * 1024)
        )
        cleanup_succeeded = True
        disk_exceeded = False
        try:
            done, _ = await asyncio.wait(
                {execution, disk_watch},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if disk_watch in done and disk_watch.result():
                disk_exceeded = True
                execution.cancel()
                await asyncio.gather(execution, return_exceptions=True)
                process = _policy_terminated_result(arguments, "disk_limit")
            else:
                process = await execution
            if process.timed_out or process.truncated or disk_exceeded:
                cleanup_succeeded = await self.cleanup(container_name)
            return DockerExecutionResult(
                process=process,
                container_name=container_name,
                cleanup_succeeded=cleanup_succeeded,
                disk_limit_exceeded=disk_exceeded,
                policy=policy,
            )
        except asyncio.CancelledError:
            execution.cancel()
            await asyncio.gather(execution, return_exceptions=True)
            await self.cleanup(container_name)
            raise
        finally:
            disk_watch.cancel()
            await asyncio.gather(disk_watch, return_exceptions=True)

    async def cleanup(self, container_name: str) -> bool:
        command = self.builder.kill_command(container_name)
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=15)
        except (OSError, TimeoutError):
            return False
        detail = (stdout + stderr).decode(errors="replace").lower()
        return process.returncode == 0 or "no such container" in detail


class DockerProcessRunner:
    """Adapts repository commands to isolated, one-shot Docker executions."""

    def __init__(
        self,
        runtime: DockerRuntime,
        *,
        workspace: Path,
        image: str,
        policy: DockerPolicy,
        run_id: str,
    ) -> None:
        self.runtime = runtime
        self.workspace = workspace.resolve(strict=True)
        self.image = image
        self.policy = policy
        self.run_id = run_id

    async def run(
        self,
        argv: Sequence[str],
        *,
        cwd: Path,
        timeout_seconds: int,
        output_limit_bytes: int,
        environment: Mapping[str, str] | None = None,
        stdin: bytes | None = None,
    ) -> ProcessResult:
        if stdin is not None:
            raise ValueError("Docker process adapter does not accept stdin")
        if not argv or any("\x00" in value for value in argv):
            raise ValueError("process arguments are invalid")
        if cwd.resolve(strict=True) != self.workspace:  # noqa: ASYNC240 - bounded preflight
            raise ValueError("Docker process cwd must be the task workspace")
        command_argv = tuple(argv)
        if command_argv[0] == "git":
            command_argv = ("git", "-c", "safe.directory=/workspace", *command_argv[1:])
        policy = replace(
            self.policy,
            timeout_seconds=min(timeout_seconds, self.policy.timeout_seconds),
            output_limit_bytes=min(output_limit_bytes, self.policy.output_limit_bytes),
        )
        suffix = uuid.uuid4().hex[:12]
        result = await self.runtime.execute(
            container_name=f"hf-{self.run_id[:12]}-{suffix}",
            image=self.image,
            workspace=self.workspace,
            command=shlex.join(command_argv),
            policy=policy,
            approved_environment=dict(environment or {}),
        )
        return result.process


async def _wait_for_disk_limit(workspace: Path, limit_bytes: int) -> bool:
    while True:
        used = await asyncio.to_thread(_directory_size, workspace)
        if used > limit_bytes:
            return True
        await asyncio.sleep(0.25)


def _directory_size(root: Path) -> int:
    total = 0
    for path in root.rglob("*"):
        try:
            if path.is_file() and not path.is_symlink():
                total += path.stat().st_size
        except OSError:
            continue
    return total


def _policy_terminated_result(arguments: list[str], reason: str) -> ProcessResult:
    return ProcessResult(
        argv=tuple(arguments),
        stdout="",
        stderr=f"execution terminated: {reason}",
        exit_code=None,
        duration_ms=0,
        timed_out=False,
        truncated=False,
        termination_reason=reason,
    )
