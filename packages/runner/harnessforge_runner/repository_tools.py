from __future__ import annotations

import re
import shlex
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from harnessforge_domain.models import ConstraintSpec, ExecutionSpec
from harnessforge_domain.tools import (
    ToolDefinition,
    ToolErrorCode,
    ToolResult,
)

from .process import BoundedProcessRunner, ProcessResult, ProcessRunner
from .workspace import WorkspaceManager, WorkspacePolicyError


class RepositoryTools:
    def __init__(
        self,
        *,
        workspace: Path,
        workspace_manager: WorkspaceManager,
        execution: ExecutionSpec,
        constraints: ConstraintSpec,
        process_runner: ProcessRunner | None = None,
    ) -> None:
        self.workspace = workspace.resolve(strict=True)
        self.workspace_manager = workspace_manager
        self.execution = execution
        self.constraints = constraints
        self.process_runner = process_runner or BoundedProcessRunner()
        self.tests_executed = False
        self.last_test_result: ToolResult | None = None
        self.last_diff = ""
        self.completion: Mapping[str, Any] | None = None

    def definitions(self) -> tuple[ToolDefinition, ...]:
        common_limit = self.execution.output_limit_bytes
        return (
            ToolDefinition(
                "read_file",
                "Read a bounded line range from a repository file.",
                _object_schema(
                    required=("path",),
                    properties={
                        "path": {"type": "string", "minLength": 1, "maxLength": 1000},
                        "start_line": {"type": "integer", "minimum": 1, "maximum": 1_000_000},
                        "end_line": {"type": "integer", "minimum": 1, "maximum": 1_000_000},
                    },
                ),
                10,
                common_limit,
                self.read_file,
            ),
            ToolDefinition(
                "search",
                "Search bounded repository text using a regular expression.",
                _object_schema(
                    required=("pattern",),
                    properties={
                        "pattern": {"type": "string", "minLength": 1, "maxLength": 500},
                        "path": {"type": "string", "minLength": 1, "maxLength": 1000},
                        "max_results": {"type": "integer", "minimum": 1, "maximum": 200},
                    },
                ),
                10,
                common_limit,
                self.search,
            ),
            ToolDefinition(
                "list_directory",
                "List repository entries with a bounded depth.",
                _object_schema(
                    properties={
                        "path": {"type": "string", "minLength": 1, "maxLength": 1000},
                        "depth": {"type": "integer", "minimum": 0, "maximum": 5},
                    }
                ),
                10,
                common_limit,
                self.list_directory,
            ),
            ToolDefinition(
                "apply_edit",
                "Replace exactly one expected text block in an allowed repository file.",
                _object_schema(
                    required=("path", "old_text", "new_text"),
                    properties={
                        "path": {"type": "string", "minLength": 1, "maxLength": 1000},
                        "old_text": {"type": "string", "minLength": 1, "maxLength": 200_000},
                        "new_text": {"type": "string", "maxLength": 200_000},
                    },
                ),
                10,
                common_limit,
                self.apply_edit,
            ),
            ToolDefinition(
                "run_tests",
                "Run the declared task tests.",
                _object_schema(),
                self.execution.timeout_seconds,
                common_limit,
                self.run_tests,
            ),
            ToolDefinition(
                "inspect_diff",
                "Inspect git status and the full working-tree diff.",
                _object_schema(),
                30,
                common_limit,
                self.inspect_diff,
            ),
            ToolDefinition(
                "finish",
                "Finish with a structured result after verification.",
                _object_schema(
                    required=("status", "summary", "tests_run", "risks"),
                    properties={
                        "status": {"enum": ["completed", "blocked"]},
                        "summary": {"type": "string", "minLength": 1, "maxLength": 5000},
                        "tests_run": {
                            "type": "array",
                            "maxItems": 1000,
                            "items": {"type": "string", "maxLength": 1000},
                        },
                        "risks": {
                            "type": "array",
                            "maxItems": 1000,
                            "items": {"type": "string", "maxLength": 1000},
                        },
                    },
                ),
                5,
                common_limit,
                self.finish,
            ),
        )

    async def read_file(self, arguments: Mapping[str, Any]) -> ToolResult:
        path = self._resolve(str(arguments["path"]))
        if path is None or not path.is_file():
            return _error("read_file", "file does not exist or is outside the workspace")
        start_line = int(arguments.get("start_line", 1))
        end_line = int(arguments.get("end_line", start_line + 399))
        if end_line < start_line or end_line - start_line > 1000:
            return _error("read_file", "line range must be ordered and contain at most 1001 lines")
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        selected = [f"{index}: {lines[index - 1]}" for index in range(start_line, min(end_line, len(lines)) + 1)]
        return ToolResult("", "read_file", True, stdout="\n".join(selected), exit_code=0)

    async def search(self, arguments: Mapping[str, Any]) -> ToolResult:
        try:
            pattern = re.compile(str(arguments["pattern"]))
        except re.error as exc:
            return _error("search", f"invalid search expression: {exc}")
        root = self._resolve(str(arguments.get("path", ".")))
        if root is None or not root.exists():
            return _error("search", "search path does not exist or is outside the workspace")
        max_results = int(arguments.get("max_results", 100))
        matches: list[str] = []
        paths = (root,) if root.is_file() else root.rglob("*")
        for path in paths:
            if not path.is_file() or ".git" in path.parts:
                continue
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeDecodeError):
                continue
            for number, line in enumerate(lines, 1):
                if pattern.search(line):
                    matches.append(f"{path.relative_to(self.workspace).as_posix()}:{number}:{line}")
                    if len(matches) >= max_results:
                        return ToolResult("", "search", True, stdout="\n".join(matches), exit_code=0, truncated=True)
        return ToolResult("", "search", True, stdout="\n".join(matches), exit_code=0)

    async def list_directory(self, arguments: Mapping[str, Any]) -> ToolResult:
        root = self._resolve(str(arguments.get("path", ".")))
        if root is None or not root.is_dir():
            return _error("list_directory", "directory does not exist or is outside the workspace")
        depth = int(arguments.get("depth", 2))
        entries: list[str] = []
        for path in sorted(root.rglob("*")):
            relative = path.relative_to(root)
            if ".git" in relative.parts or len(relative.parts) > depth + 1:
                continue
            suffix = "/" if path.is_dir() else ""
            entries.append(relative.as_posix() + suffix)
        return ToolResult("", "list_directory", True, stdout="\n".join(entries), exit_code=0)

    async def apply_edit(self, arguments: Mapping[str, Any]) -> ToolResult:
        relative = str(arguments["path"]).replace("\\", "/")
        rejection = self._write_rejection(relative)
        if rejection is not None:
            return ToolResult(
                "",
                "apply_edit",
                False,
                stderr=rejection,
                policy_rejected=True,
                error_code=ToolErrorCode.POLICY_REJECTED,
            )
        path = self._resolve(relative)
        if path is None or not path.is_file():
            return _error("apply_edit", "file does not exist or is outside the workspace")
        content = path.read_text(encoding="utf-8")
        old_text = str(arguments["old_text"])
        occurrences = content.count(old_text)
        if occurrences != 1:
            return _error("apply_edit", f"expected old_text exactly once, found {occurrences}")
        path.write_text(content.replace(old_text, str(arguments["new_text"]), 1), encoding="utf-8", newline="")
        return ToolResult("", "apply_edit", True, stdout=f"updated {relative}", exit_code=0)

    async def run_tests(self, arguments: Mapping[str, Any]) -> ToolResult:
        del arguments
        argv = shlex.split(self.execution.test_command, posix=True)
        if argv and argv[0] in {"python", "python3", "py"}:
            argv[0] = sys.executable
        result = await self.process_runner.run(
            argv,
            cwd=self.workspace,
            timeout_seconds=self.execution.timeout_seconds,
            output_limit_bytes=self.execution.output_limit_bytes,
            environment={"PYTHONHASHSEED": "0"},
        )
        self.tests_executed = True
        tool_result = ToolResult(
            "",
            "run_tests",
            result.exit_code == 0 and not result.timed_out and not result.truncated,
            stdout=result.stdout,
            stderr=result.stderr,
            exit_code=result.exit_code,
            duration_ms=result.duration_ms,
            truncated=result.truncated,
            timed_out=result.timed_out,
            error_code=(
                ToolErrorCode.TIMED_OUT
                if result.timed_out
                else ToolErrorCode.EXECUTION_FAILED
                if result.exit_code != 0 or result.truncated
                else None
            ),
        )
        self.last_test_result = tool_result
        return tool_result

    async def inspect_diff(self, arguments: Mapping[str, Any]) -> ToolResult:
        del arguments
        status = await self._git("status", "--short")
        diff = await self._git("diff", "--no-ext-diff", "--binary")
        ok = status.exit_code == 0 and diff.exit_code == 0
        self.last_diff = diff.stdout
        return ToolResult(
            "",
            "inspect_diff",
            ok,
            stdout=f"STATUS\n{status.stdout}\nDIFF\n{diff.stdout}",
            stderr=status.stderr + diff.stderr,
            exit_code=0 if ok else 1,
            duration_ms=status.duration_ms + diff.duration_ms,
            truncated=status.truncated or diff.truncated,
            data={"status": status.stdout, "diff": diff.stdout},
        )

    async def finish(self, arguments: Mapping[str, Any]) -> ToolResult:
        self.completion = dict(arguments)
        return ToolResult("", "finish", True, stdout="completion accepted", exit_code=0, data=self.completion)

    async def _git(self, *arguments: str) -> ProcessResult:
        return await self.process_runner.run(
            ("git", "-c", "core.autocrlf=false", *arguments),
            cwd=self.workspace,
            timeout_seconds=min(self.execution.timeout_seconds, 60),
            output_limit_bytes=self.execution.output_limit_bytes,
        )

    def _resolve(self, relative: str) -> Path | None:
        try:
            return self.workspace_manager.resolve_relative(self.workspace, relative)
        except WorkspacePolicyError:
            return None

    def _write_rejection(self, relative: str) -> str | None:
        normalized = relative.strip("/")
        if any(_path_contains(normalized, forbidden) for forbidden in self.constraints.forbidden_paths):
            return f"path {relative!r} is forbidden by task policy"
        if self.constraints.writable_paths and not any(
            _path_contains(normalized, writable) for writable in self.constraints.writable_paths
        ):
            return f"path {relative!r} is outside configured writable paths"
        return None


def _path_contains(candidate: str, configured: str) -> bool:
    return candidate == configured or candidate.startswith(configured.rstrip("/") + "/")


def _object_schema(
    *,
    required: tuple[str, ...] = (),
    properties: Mapping[str, Any] | None = None,
) -> Mapping[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(required),
        "properties": dict(properties or {}),
    }


def _error(name: str, detail: str) -> ToolResult:
    return ToolResult("", name, False, stderr=detail, error_code=ToolErrorCode.EXECUTION_FAILED)
