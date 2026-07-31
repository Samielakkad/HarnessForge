from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import Any

import pytest
from harnessforge_domain.tools import (
    ToolCall,
    ToolDefinition,
    ToolErrorCode,
    ToolRegistry,
    ToolResult,
)


async def execute_echo(arguments: Mapping[str, Any]) -> ToolResult:
    return ToolResult(
        tool_call_id="ignored-by-registry",
        name="echo",
        ok=True,
        stdout=str(arguments["text"]),
        exit_code=0,
    )


async def execute_slow(arguments: Mapping[str, Any]) -> ToolResult:
    del arguments
    await asyncio.sleep(5)
    return ToolResult(tool_call_id="", name="slow", ok=True)


def registry(output_limit_bytes: int = 100) -> ToolRegistry:
    return ToolRegistry(
        (
            ToolDefinition(
                name="echo",
                description="Echo strict text",
                schema={
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["text"],
                    "properties": {"text": {"type": "string"}},
                },
                timeout_seconds=1,
                output_limit_bytes=output_limit_bytes,
                executor=execute_echo,
            ),
        )
    )


@pytest.mark.asyncio
async def test_unknown_tool_fails_safely() -> None:
    result = await registry().execute(ToolCall(id="call-1", name="delete_everything", arguments={}))

    assert result.ok is False
    assert result.error_code == ToolErrorCode.UNKNOWN_TOOL


@pytest.mark.asyncio
async def test_malformed_arguments_do_not_reach_executor() -> None:
    result = await registry().execute(ToolCall(id="call-1", name="echo", arguments={"extra": 1}))

    assert result.ok is False
    assert result.error_code == ToolErrorCode.MALFORMED_ARGUMENTS
    assert "required property" in result.stderr


@pytest.mark.asyncio
async def test_tool_output_is_capped_and_marked() -> None:
    result = await registry(40).execute(
        ToolCall(id="call-1", name="echo", arguments={"text": "x" * 200})
    )

    assert result.ok is True
    assert result.truncated is True
    assert len(result.stdout.encode()) <= 40
    assert "TRUNCATED" in result.stdout


@pytest.mark.asyncio
async def test_tool_timeout_has_a_typed_error() -> None:
    tools = ToolRegistry(
        (
            ToolDefinition(
                name="slow",
                description="Never completes in budget",
                schema={"type": "object", "additionalProperties": False},
                timeout_seconds=0,
                output_limit_bytes=100,
                executor=execute_slow,
            ),
        )
    )

    result = await tools.execute(ToolCall(id="call-slow", name="slow", arguments={}))

    assert result.ok is False
    assert result.timed_out is True
    assert result.error_code == ToolErrorCode.TIMED_OUT
