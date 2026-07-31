from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ProcessResult:
    argv: tuple[str, ...]
    stdout: str
    stderr: str
    exit_code: int | None
    duration_ms: int
    timed_out: bool
    truncated: bool
    termination_reason: str | None


class ProcessRunner(Protocol):
    async def run(
        self,
        argv: Sequence[str],
        *,
        cwd: Path,
        timeout_seconds: int,
        output_limit_bytes: int,
        environment: Mapping[str, str] | None = None,
        stdin: bytes | None = None,
    ) -> ProcessResult: ...


class BoundedProcessRunner:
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
        if not argv or any("\x00" in argument for argument in argv):
            raise ValueError("process arguments are invalid")
        workspace = cwd.resolve(strict=True)  # noqa: ASYNC240 - one bounded preflight filesystem check
        started = asyncio.get_running_loop().time()
        process_environment = dict(os.environ)
        if environment is not None:
            process_environment.update(environment)

        if sys.platform == "win32":
            process = await asyncio.create_subprocess_exec(
                *argv,
                cwd=workspace,
                env=process_environment,
                stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            )
        else:
            process = await asyncio.create_subprocess_exec(
                *argv,
                cwd=workspace,
                env=process_environment,
                stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,
            )
        if stdin is not None:
            assert process.stdin is not None
            process.stdin.write(stdin)
            await process.stdin.drain()
            process.stdin.close()

        total_bytes = 0
        overflow = asyncio.Event()

        async def read_stream(reader: asyncio.StreamReader | None) -> bytes:
            nonlocal total_bytes
            if reader is None:
                return b""
            chunks: list[bytes] = []
            while chunk := await reader.read(65_536):
                remaining = output_limit_bytes - total_bytes
                if remaining > 0:
                    accepted = chunk[:remaining]
                    chunks.append(accepted)
                    total_bytes += len(accepted)
                if len(chunk) > max(remaining, 0):
                    overflow.set()
            return b"".join(chunks)

        stdout_task = asyncio.create_task(read_stream(process.stdout))
        stderr_task = asyncio.create_task(read_stream(process.stderr))
        process_task = asyncio.create_task(process.wait())
        overflow_task = asyncio.create_task(overflow.wait())
        timed_out = False
        truncated = False
        termination_reason: str | None = None
        try:
            try:
                done, _ = await asyncio.wait(
                    {process_task, overflow_task},
                    timeout=timeout_seconds,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if not done:
                    timed_out = True
                    termination_reason = "timeout"
                    await _kill_process_tree(process)
                elif overflow_task in done and overflow.is_set():
                    truncated = True
                    termination_reason = "output_limit"
                    await _kill_process_tree(process)
                await process_task
            except asyncio.CancelledError:
                await _kill_process_tree(process)
                raise
        finally:
            overflow_task.cancel()
            await asyncio.gather(overflow_task, return_exceptions=True)

        stdout, stderr = await asyncio.gather(stdout_task, stderr_task)
        marker = b"\n[HARNESSFORGE OUTPUT TRUNCATED]"
        if truncated:
            if len(stderr) >= len(marker):
                stderr = stderr[: len(stderr) - len(marker)] + marker
            elif len(stdout) >= len(marker):
                stdout = stdout[: len(stdout) - len(marker)] + marker
            else:
                combined = (stdout + stderr)[: max(output_limit_bytes - len(marker), 0)]
                stdout = combined + marker[: output_limit_bytes - len(combined)]
                stderr = b""
        duration_ms = round((asyncio.get_running_loop().time() - started) * 1000)
        return ProcessResult(
            argv=tuple(argv),
            stdout=stdout.decode(errors="replace"),
            stderr=stderr.decode(errors="replace"),
            exit_code=process.returncode,
            duration_ms=duration_ms,
            timed_out=timed_out,
            truncated=truncated,
            termination_reason=termination_reason,
        )


async def _kill_process_tree(process: asyncio.subprocess.Process) -> None:
    if process.returncode is not None:
        return
    if sys.platform == "win32":
        terminator = await asyncio.create_subprocess_exec(
            "taskkill",
            "/PID",
            str(process.pid),
            "/T",
            "/F",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await terminator.wait()
    else:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
    try:
        await asyncio.wait_for(process.wait(), timeout=5)
    except TimeoutError:
        process.kill()
        await process.wait()
