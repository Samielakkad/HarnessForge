from __future__ import annotations

import sys
from pathlib import Path

import pytest
from harnessforge_runner import BoundedProcessRunner


@pytest.mark.asyncio
async def test_process_runner_captures_exit_and_streams(tmp_path: Path) -> None:
    result = await BoundedProcessRunner().run(
        (sys.executable, "-c", "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)"),
        cwd=tmp_path,
        timeout_seconds=10,
        output_limit_bytes=10_000,
    )

    assert result.exit_code == 3
    assert result.stdout.strip() == "out"
    assert result.stderr.strip() == "err"
    assert result.timed_out is False


@pytest.mark.asyncio
async def test_process_runner_kills_on_output_limit(tmp_path: Path) -> None:
    result = await BoundedProcessRunner().run(
        (sys.executable, "-c", "print('x' * 1000000, flush=True)"),
        cwd=tmp_path,
        timeout_seconds=10,
        output_limit_bytes=2048,
    )

    assert result.truncated is True
    assert result.termination_reason == "output_limit"
    assert len((result.stdout + result.stderr).encode()) <= 2048
    assert "HARNESSFORGE OUTPUT TRUNCATED" in result.stdout + result.stderr

