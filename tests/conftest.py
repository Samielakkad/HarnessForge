from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest


@pytest.fixture
def valid_manifest_data() -> Mapping[str, Any]:
    return {
        "schema_version": 1,
        "id": "parser-regression",
        "title": "Fix deterministic parser regression",
        "repository": {
            "url": "https://github.com/harnessforge/fixture-parser",
            "base_commit": "a" * 40,
        },
        "task": {
            "source_issue_url": "https://github.com/harnessforge/fixture-parser/issues/1",
            "statement": "Preserve quoted separators when parsing a configuration line.",
        },
        "environment": {
            "image": "python:3.12-slim@sha256:" + "b" * 64,
            "setup_command": "python -m compileall -q .",
            "network_during_setup": False,
        },
        "execution": {
            "test_command": "python -m unittest -v",
            "timeout_seconds": 900,
            "cpu_limit": 2,
            "memory_mb": 4096,
            "pid_limit": 256,
            "disk_mb": 2048,
            "output_limit_bytes": 5_000_000,
        },
        "constraints": {
            "writable_paths": ["src", "tests"],
            "forbidden_paths": [".github/workflows", "secrets"],
        },
        "evaluation": {
            "required_tests": ["tests.test_parser.ParserTest.test_quoted_separator"],
            "regression_command": "python -m unittest -v",
            "policy_gates": ["forbidden-paths", "runtime-network-disabled"],
        },
    }

