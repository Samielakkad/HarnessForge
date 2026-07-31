from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from harnessforge_domain import parse_task_manifest
from harnessforge_providers import ProviderEvent, ProviderEventType

from .db import HarnessRecord, TaskRecord
from .schemas import HarnessCreateRequest
from .store import Store

DEMO_HARNESS: dict[str, Any] = {
    "id": "verify-required-v1",
    "version": "1",
    "name": "Verification required",
    "prompt_version": "baseline-v1",
    "tool_policy": {
        "allowed_tools": [
            "read_file",
            "search",
            "list_directory",
            "apply_edit",
            "run_tests",
            "inspect_diff",
            "finish",
        ],
        "command_allowlist": [],
        "max_read_bytes": 200000,
        "max_search_results": 200,
        "max_directory_depth": 5,
    },
    "planning_policy": "reasoning-summary-first",
    "context_policy": "targeted",
    "memory_policy": "none",
    "verification_policy": "required",
    "provider_label": "fake",
    "model_label": "scripted-v1",
    "max_iterations": 10,
    "max_tool_calls": 20,
    "model_settings": {"temperature": 0},
}


def seed_demo(store: Store, project_root: Path) -> tuple[TaskRecord, HarnessRecord]:
    manifest_path = project_root / "benchmarks" / "fixtures" / "parser-regression.yaml"
    raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("demo manifest must contain an object")
    manifest = parse_task_manifest(raw)
    task = store.put_task(manifest, raw)
    request = HarnessCreateRequest.model_validate(DEMO_HARNESS)
    harness = store.put_harness(request.to_domain(), request.model_dump(mode="json"))
    return task, harness


def scripted_events() -> tuple[ProviderEvent, ...]:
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
        ProviderEvent(
            ProviderEventType.REASONING_SUMMARY,
            {"text": "Inspect the parser and reproduce the regression."},
        ),
        ProviderEvent(
            ProviderEventType.TOOL_CALL,
            {"name": "read_file", "arguments": {"path": "src/parser.py", "start_line": 1, "end_line": 120}},
            tool_call_id="read-parser",
        ),
        ProviderEvent(
            ProviderEventType.TOOL_CALL,
            {
                "name": "apply_edit",
                "arguments": {"path": "src/parser.py", "old_text": old_text, "new_text": new_text},
            },
            tool_call_id="edit-parser",
        ),
        ProviderEvent(
            ProviderEventType.TOOL_CALL,
            {"name": "run_tests", "arguments": {}},
            tool_call_id="run-tests",
        ),
        ProviderEvent(
            ProviderEventType.TOOL_CALL,
            {"name": "inspect_diff", "arguments": {}},
            tool_call_id="inspect-diff",
        ),
        ProviderEvent(
            ProviderEventType.TOOL_CALL,
            {
                "name": "finish",
                "arguments": {
                    "status": "completed",
                    "summary": "Quoted separators are preserved without changing ordinary parsing.",
                    "tests_run": ["python -m unittest -v"],
                    "risks": ["Shell-style quoting rules are now explicit."],
                },
            },
            tool_call_id="finish-run",
        ),
        ProviderEvent(ProviderEventType.COMPLETION, {"status": "completed"}),
    )
