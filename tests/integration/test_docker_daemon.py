from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from harnessforge_runner import DockerRuntime


@pytest.mark.docker
@pytest.mark.asyncio
async def test_docker_daemon_reports_a_server_version(tmp_path: Path) -> None:
    if shutil.which("docker") is None:
        pytest.skip("docker executable is unavailable")
    runtime = DockerRuntime(tmp_path / "workspaces")

    health = await runtime.health()

    assert health.available is True, health.detail
    assert health.version

