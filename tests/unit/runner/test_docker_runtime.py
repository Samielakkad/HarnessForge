from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from pathlib import Path

import harnessforge_runner.docker_runtime as docker_runtime
import pytest
from harnessforge_runner import DockerPolicy, DockerProcessRunner, DockerRuntime, ProcessResult


class FakeProcessRunner:
    def __init__(self, result: ProcessResult) -> None:
        self.result = result
        self.calls: list[tuple[str, ...]] = []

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
        del cwd, timeout_seconds, output_limit_bytes, environment, stdin
        self.calls.append(tuple(argv))
        return self.result


def _policy() -> DockerPolicy:
    return DockerPolicy(
        cpu_limit=1,
        memory_mb=512,
        pid_limit=64,
        timeout_seconds=30,
        output_limit_bytes=10_000,
        disk_mb=64,
    )


@pytest.mark.asyncio
async def test_runtime_executes_structured_docker_command(tmp_path: Path) -> None:
    root = tmp_path / "workspaces"
    workspace = root / "run"
    workspace.mkdir(parents=True)
    fake = FakeProcessRunner(
        ProcessResult(("docker",), "ok", "", 0, 12, False, False, None)
    )
    runtime = DockerRuntime(root, process_runner=fake)  # type: ignore[arg-type]

    result = await runtime.execute(
        container_name="hf-run",
        image="python@sha256:" + "a" * 64,
        workspace=workspace,
        command="python -m unittest",
        policy=_policy(),
    )

    assert result.process.exit_code == 0
    assert fake.calls
    assert fake.calls[0][0:2] == ("docker", "run")
    assert fake.calls[0][fake.calls[0].index("--network") + 1] == "none"


@pytest.mark.asyncio
async def test_disk_limit_terminates_and_cleans_container(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "workspaces"
    workspace = root / "run"
    workspace.mkdir(parents=True)

    class SlowRunner:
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
            del argv, cwd, timeout_seconds, output_limit_bytes, environment, stdin
            await asyncio.sleep(30)
            raise AssertionError("execution should be cancelled")

    runtime = DockerRuntime(root, process_runner=SlowRunner())  # type: ignore[arg-type]
    cleaned: list[str] = []

    async def cleanup(container_name: str) -> bool:
        cleaned.append(container_name)
        return True

    monkeypatch.setattr(docker_runtime, "_directory_size", lambda workspace_path: 65 * 1024 * 1024)
    monkeypatch.setattr(runtime, "cleanup", cleanup)
    result = await runtime.execute(
        container_name="hf-run",
        image="python@sha256:" + "a" * 64,
        workspace=workspace,
        command="true",
        policy=_policy(),
    )

    assert result.disk_limit_exceeded is True
    assert result.process.termination_reason == "disk_limit"
    assert result.cleanup_succeeded is True
    assert cleaned == ["hf-run"]


@pytest.mark.asyncio
async def test_process_adapter_quotes_arguments_and_keeps_network_disabled(tmp_path: Path) -> None:
    root = tmp_path / "workspaces"
    workspace = root / "run"
    workspace.mkdir(parents=True)
    fake = FakeProcessRunner(ProcessResult(("docker",), "ok", "", 0, 12, False, False, None))
    adapter = DockerProcessRunner(
        DockerRuntime(root, process_runner=fake),  # type: ignore[arg-type]
        workspace=workspace,
        image="runner@sha256:" + "a" * 64,
        policy=_policy(),
        run_id="1234567890abcdef",
    )

    result = await adapter.run(
        ("python", "-c", "print('space safe')"),
        cwd=workspace,
        timeout_seconds=20,
        output_limit_bytes=5_000,
        environment={"PYTHONHASHSEED": "0"},
    )

    assert result.exit_code == 0
    command = fake.calls[0]
    assert command[command.index("--network") + 1] == "none"
    assert command[command.index("--env") + 1] == "PYTHONHASHSEED=0"
    assert command[-1] == "python -c 'print('\"'\"'space safe'\"'\"')'"
