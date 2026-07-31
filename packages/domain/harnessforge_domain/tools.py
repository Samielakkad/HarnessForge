from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from jsonschema import Draft202012Validator


class ToolErrorCode(StrEnum):
    UNKNOWN_TOOL = "unknown_tool"
    MALFORMED_ARGUMENTS = "malformed_arguments"
    POLICY_REJECTED = "policy_rejected"
    TIMED_OUT = "timed_out"
    EXECUTION_FAILED = "execution_failed"


@dataclass(frozen=True, slots=True)
class ToolCall:
    id: str
    name: str
    arguments: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class ToolResult:
    tool_call_id: str
    name: str
    ok: bool
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    duration_ms: int = 0
    truncated: bool = False
    timed_out: bool = False
    policy_rejected: bool = False
    error_code: ToolErrorCode | None = None
    data: Mapping[str, Any] | None = None


ToolExecutor = Callable[[Mapping[str, Any]], Awaitable[ToolResult]]


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    name: str
    description: str
    schema: Mapping[str, Any]
    timeout_seconds: int
    output_limit_bytes: int
    executor: ToolExecutor


class ToolRegistry:
    def __init__(self, definitions: tuple[ToolDefinition, ...]) -> None:
        if len({definition.name for definition in definitions}) != len(definitions):
            raise ValueError("tool names must be unique")
        self._definitions = {definition.name: definition for definition in definitions}
        self._validators = {
            definition.name: Draft202012Validator(definition.schema)
            for definition in definitions
        }

    @property
    def schemas(self) -> tuple[Mapping[str, Any], ...]:
        return tuple(
            {
                "name": definition.name,
                "description": definition.description,
                "parameters": definition.schema,
            }
            for definition in self._definitions.values()
        )

    def schemas_for(self, allowed_tools: tuple[str, ...]) -> tuple[Mapping[str, Any], ...]:
        allowed = set(allowed_tools)
        return tuple(schema for schema in self.schemas if schema["name"] in allowed)

    async def execute(self, call: ToolCall) -> ToolResult:
        started = time.monotonic()
        definition = self._definitions.get(call.name)
        if definition is None:
            return ToolResult(
                tool_call_id=call.id,
                name=call.name,
                ok=False,
                duration_ms=_duration_ms(started),
                error_code=ToolErrorCode.UNKNOWN_TOOL,
                stderr=f"unknown tool: {call.name}",
            )

        errors = sorted(
            self._validators[call.name].iter_errors(dict(call.arguments)),
            key=lambda error: list(error.path),
        )
        if errors:
            detail = "; ".join(
                f"{'.'.join(str(part) for part in error.path) or '$'}: {error.message}"
                for error in errors
            )
            return ToolResult(
                tool_call_id=call.id,
                name=call.name,
                ok=False,
                duration_ms=_duration_ms(started),
                error_code=ToolErrorCode.MALFORMED_ARGUMENTS,
                stderr=detail,
            )

        try:
            result = await asyncio.wait_for(
                definition.executor(call.arguments),
                timeout=definition.timeout_seconds,
            )
        except TimeoutError:
            return ToolResult(
                tool_call_id=call.id,
                name=call.name,
                ok=False,
                duration_ms=_duration_ms(started),
                timed_out=True,
                error_code=ToolErrorCode.TIMED_OUT,
                stderr=f"tool exceeded {definition.timeout_seconds} second timeout",
            )
        stdout, stdout_truncated = _truncate(result.stdout, definition.output_limit_bytes)
        remaining = max(definition.output_limit_bytes - len(stdout.encode()), 0)
        stderr, stderr_truncated = _truncate(result.stderr, remaining)
        return ToolResult(
            tool_call_id=call.id,
            name=call.name,
            ok=result.ok,
            stdout=stdout,
            stderr=stderr,
            exit_code=result.exit_code,
            duration_ms=result.duration_ms or _duration_ms(started),
            truncated=result.truncated or stdout_truncated or stderr_truncated,
            timed_out=result.timed_out,
            policy_rejected=result.policy_rejected,
            error_code=result.error_code,
            data=result.data,
        )


def _duration_ms(started: float) -> int:
    return max(0, round((time.monotonic() - started) * 1000))


def _truncate(value: str, limit_bytes: int) -> tuple[str, bool]:
    encoded = value.encode()
    if len(encoded) <= limit_bytes:
        return value, False
    marker = b"\n[HARNESSFORGE OUTPUT TRUNCATED]"
    available = max(limit_bytes - len(marker), 0)
    return (encoded[:available] + marker[: limit_bytes - available]).decode(errors="replace"), True
