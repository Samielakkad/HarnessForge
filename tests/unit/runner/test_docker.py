from __future__ import annotations

from pathlib import Path

import pytest
from harnessforge_runner import DockerCommandBuilder, DockerPolicy, DockerPolicyError


@pytest.fixture
def policy() -> DockerPolicy:
    return DockerPolicy(
        cpu_limit=2,
        memory_mb=4096,
        pid_limit=256,
        timeout_seconds=900,
        output_limit_bytes=5_000_000,
        disk_mb=2048,
    )


def test_runtime_command_enforces_isolation(tmp_path: Path, policy: DockerPolicy) -> None:
    root = tmp_path / "workspaces"
    workspace = root / "run-1"
    workspace.mkdir(parents=True)

    command = DockerCommandBuilder(root).run_command(
        container_name="hf-run-1",
        image="python@sha256:" + "a" * 64,
        workspace=workspace,
        command="python -m unittest",
        policy=policy,
        approved_environment={"PYTHONHASHSEED": "0"},
    )

    joined = " ".join(command)
    assert "--network none" in joined
    assert "--user 65532:65532" in joined
    assert "--cap-drop ALL" in joined
    assert "no-new-privileges:true" in command
    assert "--stop-timeout 5" in joined
    assert "--ulimit nofile=1024:1024" in joined
    assert "/var/run/docker.sock" not in joined
    assert f"source={Path.home()},target=" not in joined
    assert ".ssh" not in joined
    assert command[-3:] == ["/bin/sh", "-lc", "python -m unittest"]


def test_workspace_outside_root_is_rejected(tmp_path: Path, policy: DockerPolicy) -> None:
    root = tmp_path / "workspaces"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()

    with pytest.raises(DockerPolicyError, match="below the configured root"):
        DockerCommandBuilder(root).run_command(
            container_name="hf-run-1",
            image="python:3.12",
            workspace=outside,
            command="true",
            policy=policy,
        )


def test_secret_like_environment_is_rejected(tmp_path: Path, policy: DockerPolicy) -> None:
    root = tmp_path / "workspaces"
    workspace = root / "run-1"
    workspace.mkdir(parents=True)

    with pytest.raises(DockerPolicyError, match="secret-like"):
        DockerCommandBuilder(root).run_command(
            container_name="hf-run-1",
            image="python:3.12",
            workspace=workspace,
            command="true",
            policy=policy,
            approved_environment={"GITHUB_TOKEN": "not-allowed"},
        )
