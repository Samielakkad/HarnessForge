from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import AsyncIterator, Mapping
from pathlib import Path
from typing import Any

import pytest
from harnessforge_domain.models import (
    ConstraintSpec,
    ExecutionSpec,
    HarnessConfig,
    RunEventType,
    ToolPolicy,
)
from harnessforge_domain.tools import ToolRegistry
from harnessforge_providers import (
    AgentLoop,
    ProviderEvent,
    ProviderEventType,
    ProviderRequest,
    ScriptedFakeProvider,
)
from harnessforge_runner import RepositoryTools, WorkspaceManager


def _materialize_fixture(tmp_path: Path) -> tuple[WorkspaceManager, Path]:
    fixture = Path(__file__).parents[2] / "benchmarks" / "fixtures" / "parser-regression"
    manager = WorkspaceManager(tmp_path / "workspaces")
    workspace = manager.create("fixture")
    shutil.copytree(fixture, workspace, dirs_exist_ok=True)
    environment = dict(os.environ)
    environment.update(
        {
            "GIT_AUTHOR_NAME": "HarnessForge",
            "GIT_AUTHOR_EMAIL": "fixture@harnessforge.invalid",
            "GIT_AUTHOR_DATE": "2025-01-01T00:00:00Z",
            "GIT_COMMITTER_NAME": "HarnessForge",
            "GIT_COMMITTER_EMAIL": "fixture@harnessforge.invalid",
            "GIT_COMMITTER_DATE": "2025-01-01T00:00:00Z",
        }
    )
    for command in (
        ("git", "init", "--quiet", "--initial-branch=main"),
        ("git", "config", "core.autocrlf", "false"),
        ("git", "add", "."),
        ("git", "commit", "--quiet", "-m", "fixture: parser regression"),
    ):
        subprocess.run(command, cwd=workspace, env=environment, check=True, capture_output=True)
    return manager, workspace


def _script() -> tuple[ProviderEvent, ...]:
    old_text = '''def parse_settings(line: str) -> dict[str, str]:
    """Parse comma-separated key/value settings."""

    return dict(part.split("=", 1) for part in line.split(","))
'''
    new_text = '''import shlex


def parse_settings(line: str) -> dict[str, str]:
    """Parse comma-separated key/value settings."""

    lexer = shlex.shlex(line, posix=True)
    lexer.whitespace = ","
    lexer.whitespace_split = True
    return dict(part.split("=", 1) for part in lexer)
'''
    return (
        ProviderEvent(ProviderEventType.REASONING_SUMMARY, {"text": "Inspect the failing parser."}),
        ProviderEvent(
            ProviderEventType.TOOL_CALL,
            {"name": "read_file", "arguments": {"path": "src/parser.py"}},
            tool_call_id="call-read",
        ),
        ProviderEvent(
            ProviderEventType.TOOL_CALL,
            {
                "name": "apply_edit",
                "arguments": {"path": "src/parser.py", "old_text": old_text, "new_text": new_text},
            },
            tool_call_id="call-edit",
        ),
        ProviderEvent(
            ProviderEventType.TOOL_CALL,
            {"name": "run_tests", "arguments": {}},
            tool_call_id="call-test",
        ),
        ProviderEvent(
            ProviderEventType.TOOL_CALL,
            {"name": "inspect_diff", "arguments": {}},
            tool_call_id="call-diff",
        ),
        ProviderEvent(
            ProviderEventType.TOOL_CALL,
            {
                "name": "finish",
                "arguments": {
                    "status": "completed",
                    "summary": "Preserved quoted separators with shlex tokenization.",
                    "tests_run": ["python -m unittest -v"],
                    "risks": [],
                },
            },
            tool_call_id="call-finish",
        ),
        ProviderEvent(ProviderEventType.COMPLETION, {"status": "completed"}),
    )


@pytest.mark.integration
@pytest.mark.asyncio
async def test_fake_agent_executes_real_fixture_workflow(tmp_path: Path) -> None:
    manager, workspace = _materialize_fixture(tmp_path)
    execution = ExecutionSpec(
        test_command="python -m unittest -v",
        timeout_seconds=30,
        cpu_limit=2,
        memory_mb=1024,
        pid_limit=128,
        disk_mb=512,
        output_limit_bytes=100_000,
    )
    repository_tools = RepositoryTools(
        workspace=workspace,
        workspace_manager=manager,
        execution=execution,
        constraints=ConstraintSpec(writable_paths=("src", "tests"), forbidden_paths=(".git",)),
    )
    harness = HarnessConfig(
        id="verify-required",
        version="1",
        name="Verification required",
        prompt_version="baseline-v1",
        tool_policy=ToolPolicy(allowed_tools=tuple(item.name for item in repository_tools.definitions())),
        planning_policy="none",
        context_policy="targeted",
        memory_policy="none",
        verification_policy="required",
        provider_label="fake",
        model_label="scripted-v1",
        max_iterations=10,
        max_tool_calls=10,
    )
    events: list[tuple[RunEventType, Mapping[str, Any]]] = []

    async def emit(event_type: RunEventType, payload: Mapping[str, Any]) -> None:
        events.append((event_type, payload))

    outcome = await AgentLoop(
        provider=ScriptedFakeProvider(_script()),
        registry=ToolRegistry(repository_tools.definitions()),
        harness=harness,
        emit=emit,
    ).run("Fix quoted separators in the parser.")

    assert outcome.completed is True
    assert outcome.verified is True
    assert outcome.tool_calls == 5
    assert repository_tools.tests_executed is True
    assert repository_tools.completion is not None
    assert "shlex" in (workspace / "src" / "parser.py").read_text(encoding="utf-8")
    assert RunEventType.FILE_CHANGE in {event_type for event_type, _ in events}
    assert RunEventType.TEST in {event_type for event_type, _ in events}
    assert RunEventType.COMMAND in {event_type for event_type, _ in events}


class _TurnProvider:
    def __init__(self) -> None:
        self.requests: list[ProviderRequest] = []

    async def stream(self, request: ProviderRequest) -> AsyncIterator[ProviderEvent]:
        self.requests.append(request)
        if len(self.requests) == 1:
            yield ProviderEvent(
                ProviderEventType.TOOL_CALL,
                {"name": "read_file", "arguments": {"path": "src/parser.py"}},
                tool_call_id="call-read-exact",
            )
        else:
            yield ProviderEvent(
                ProviderEventType.TOOL_CALL,
                {
                    "name": "finish",
                    "arguments": {
                        "status": "completed",
                        "summary": "Inspected parser without changing it.",
                        "tests_run": [],
                        "risks": [],
                    },
                },
                tool_call_id="call-finish-exact",
            )
        yield ProviderEvent(ProviderEventType.COMPLETION, {"status": "completed"})


@pytest.mark.integration
@pytest.mark.asyncio
async def test_agent_loop_returns_tool_results_on_the_next_provider_turn(tmp_path: Path) -> None:
    manager, workspace = _materialize_fixture(tmp_path)
    repository_tools = RepositoryTools(
        workspace=workspace,
        workspace_manager=manager,
        execution=ExecutionSpec(
            test_command="python -m unittest -v",
            timeout_seconds=30,
            cpu_limit=2,
            memory_mb=1024,
            pid_limit=128,
            disk_mb=512,
            output_limit_bytes=100_000,
        ),
        constraints=ConstraintSpec(writable_paths=("src", "tests"), forbidden_paths=(".git",)),
    )
    provider = _TurnProvider()
    harness = HarnessConfig(
        id="multi-turn",
        version="1",
        name="Multi-turn",
        prompt_version="baseline-v1",
        tool_policy=ToolPolicy(allowed_tools=tuple(item.name for item in repository_tools.definitions())),
        planning_policy="none",
        context_policy="targeted",
        memory_policy="none",
        verification_policy="optional",
        provider_label="test",
        model_label="test-model",
        max_iterations=3,
        max_tool_calls=3,
    )

    async def emit(_event_type: RunEventType, _payload: Mapping[str, Any]) -> None:
        return None

    outcome = await AgentLoop(
        provider=provider,
        registry=ToolRegistry(repository_tools.definitions()),
        harness=harness,
        emit=emit,
    ).run("Inspect the parser.")

    assert outcome.completed is True
    assert len(provider.requests) == 2
    second_turn = provider.requests[1].messages
    assert second_turn[-2]["tool_call_id"] == "call-read-exact"
    assert second_turn[-1]["tool_call_id"] == "call-read-exact"
    assert second_turn[-1]["role"] == "tool"
    assert "parse_settings" in second_turn[-1]["content"]["stdout"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_agent_loop_rejects_tools_outside_harness_allowlist(tmp_path: Path) -> None:
    manager, workspace = _materialize_fixture(tmp_path)
    execution = ExecutionSpec(
        test_command="python -m unittest -v",
        timeout_seconds=30,
        cpu_limit=2,
        memory_mb=1024,
        pid_limit=128,
        disk_mb=512,
        output_limit_bytes=100_000,
    )
    repository_tools = RepositoryTools(
        workspace=workspace,
        workspace_manager=manager,
        execution=execution,
        constraints=ConstraintSpec(writable_paths=("src",), forbidden_paths=(".git",)),
    )
    provider = _TurnProvider()
    harness = HarnessConfig(
        id="read-only",
        version="1",
        name="Read only",
        prompt_version="baseline-v1",
        tool_policy=ToolPolicy(allowed_tools=("finish",)),
        planning_policy="none",
        context_policy="targeted",
        memory_policy="none",
        verification_policy="optional",
        provider_label="test",
        model_label="test-model",
        max_iterations=1,
        max_tool_calls=2,
    )
    events: list[tuple[RunEventType, Mapping[str, Any]]] = []

    async def emit(event_type: RunEventType, payload: Mapping[str, Any]) -> None:
        events.append((event_type, payload))

    outcome = await AgentLoop(
        provider=provider,
        registry=ToolRegistry(repository_tools.definitions()),
        harness=harness,
        emit=emit,
    ).run("Do not read files.")

    assert outcome.completed is False
    assert outcome.policy_violations == 1
    assert len(provider.requests[0].tools) == 1
    assert provider.requests[0].tools[0]["name"] == "finish"
    assert any(
        event_type == RunEventType.POLICY_DECISION and payload.get("reason") == "tool_not_allowed"
        for event_type, payload in events
    )
