from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from typing import Any, Never, cast
from urllib.parse import urlparse

from .models import (
    ConstraintSpec,
    EnvironmentSpec,
    EvaluationSpec,
    ExecutionSpec,
    RepositorySpec,
    TaskManifest,
    TaskSpec,
)

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,127}$")
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_POLICY_RE = re.compile(r"^[a-z][a-z0-9._-]{1,127}$")
_DRIVE_RE = re.compile(r"^[A-Za-z]:")


class ManifestValidationError(ValueError):
    def __init__(self, errors: Sequence[str]) -> None:
        self.errors = tuple(errors)
        super().__init__("invalid task manifest: " + "; ".join(self.errors))


def _fail(message: str) -> Never:
    raise ManifestValidationError([message])


def _mapping(value: Any, path: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        _fail(f"{path} must be an object")
    return value


def _string(
    value: Any,
    path: str,
    *,
    min_length: int = 0,
    max_length: int = 100_000,
    nullable: bool = False,
) -> str | None:
    if value is None and nullable:
        return None
    if not isinstance(value, str):
        _fail(f"{path} must be a string")
    if len(value) < min_length or len(value) > max_length:
        _fail(f"{path} length must be between {min_length} and {max_length}")
    if "\x00" in value:
        _fail(f"{path} must not contain NUL bytes")
    return value


def _number(
    value: Any,
    path: str,
    *,
    minimum: float,
    maximum: float,
    integer: bool = False,
) -> int | float:
    if isinstance(value, bool):
        _fail(f"{path} must be {'an integer' if integer else 'a number'}")
    if integer:
        if not isinstance(value, int):
            _fail(f"{path} must be an integer")
        result: int | float = value
    else:
        if not isinstance(value, (int, float)):
            _fail(f"{path} must be a number")
        result = value
    if result < minimum or result > maximum:
        _fail(f"{path} must be between {minimum:g} and {maximum:g}")
    return result


def _array(value: Any, path: str) -> Sequence[Any]:
    if isinstance(value, str) or not isinstance(value, Sequence):
        _fail(f"{path} must be an array")
    return cast(Sequence[Any], value)


def _known_fields(value: Mapping[str, Any], path: str, fields: set[str]) -> None:
    extras = sorted(set(value) - fields)
    if extras:
        _fail(f"{path} contains unknown fields: {', '.join(extras)}")


def _safe_path(value: Any, path: str) -> str:
    item = _string(value, path, min_length=1, max_length=1000)
    assert item is not None
    normalized = item.replace("\\", "/")
    if normalized.startswith("/") or _DRIVE_RE.match(normalized):
        _fail(f"{path} must be relative to the task workspace")
    if any(part == ".." for part in normalized.split("/")):
        _fail(f"{path} must not traverse outside the task workspace")
    if any(part in {"", "."} for part in normalized.split("/")):
        _fail(f"{path} must be normalized without empty or dot segments")
    return normalized


def _command(value: Any, path: str, *, nullable: bool = False) -> str | None:
    command = _string(value, path, min_length=1, max_length=10_000, nullable=nullable)
    if command is None:
        return None
    if any(ord(character) < 32 and character not in "\t\r\n" for character in command):
        _fail(f"{path} contains unsupported control characters")
    return command


def _github_repository_url(value: Any, path: str) -> str:
    url = _string(value, path, min_length=1, max_length=500)
    assert url is not None
    parsed = urlparse(url)
    segments = [segment for segment in parsed.path.strip("/").split("/") if segment]
    if parsed.scheme != "https" or parsed.hostname != "github.com" or len(segments) != 2:
        _fail(f"{path} must be a canonical HTTPS GitHub repository URL")
    return f"https://github.com/{segments[0]}/{segments[1].removesuffix('.git')}"


def parse_task_manifest(data: Mapping[str, Any]) -> TaskManifest:
    root = _mapping(data, "manifest")
    _known_fields(
        root,
        "manifest",
        {
            "schema_version",
            "id",
            "title",
            "repository",
            "task",
            "environment",
            "execution",
            "constraints",
            "evaluation",
        },
    )

    errors: list[str] = []

    def capture(function: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            return function(*args, **kwargs)
        except ManifestValidationError as exc:
            errors.extend(exc.errors)
            return None

    schema_version = capture(_number, root.get("schema_version"), "schema_version", minimum=1, maximum=1, integer=True)
    manifest_id = capture(_string, root.get("id"), "id", min_length=3, max_length=128)
    if manifest_id is not None and not _ID_RE.fullmatch(manifest_id):
        errors.append("id must use lowercase letters, digits, dots, underscores, or hyphens")
    title = capture(_string, root.get("title"), "title", min_length=3, max_length=200)

    repository = capture(_mapping, root.get("repository"), "repository") or {}
    capture(_known_fields, repository, "repository", {"url", "base_commit"})
    repository_url = capture(_github_repository_url, repository.get("url"), "repository.url")
    base_commit = capture(
        _string,
        repository.get("base_commit"),
        "repository.base_commit",
        min_length=1,
        max_length=100,
    )
    if base_commit is not None and not _SHA_RE.fullmatch(base_commit):
        errors.append("repository.base_commit must be an exact lowercase 40-character SHA")

    task = capture(_mapping, root.get("task"), "task") or {}
    capture(_known_fields, task, "task", {"source_issue_url", "statement"})
    statement = capture(_string, task.get("statement"), "task.statement", min_length=10)
    source_issue_url = capture(
        _string,
        task.get("source_issue_url"),
        "task.source_issue_url",
        max_length=500,
        nullable=True,
    )

    environment = capture(_mapping, root.get("environment"), "environment") or {}
    capture(_known_fields, environment, "environment", {"image", "setup_command", "network_during_setup"})
    image = capture(_string, environment.get("image"), "environment.image", min_length=1, max_length=500)
    if image is not None and not (
        image.endswith(":local") or re.fullmatch(r"[^\s@]+@sha256:[0-9a-f]{64}", image)
    ):
        errors.append(
            "environment.image must be a local HarnessForge image or an immutable sha256 digest reference"
        )
    setup_command = capture(_command, environment.get("setup_command"), "environment.setup_command", nullable=True)
    network_during_setup = environment.get("network_during_setup")
    if not isinstance(network_during_setup, bool):
        errors.append("environment.network_during_setup must be a boolean")

    execution = capture(_mapping, root.get("execution"), "execution") or {}
    capture(
        _known_fields,
        execution,
        "execution",
        {
            "test_command",
            "timeout_seconds",
            "cpu_limit",
            "memory_mb",
            "pid_limit",
            "disk_mb",
            "output_limit_bytes",
        },
    )
    test_command = capture(_command, execution.get("test_command"), "execution.test_command")
    timeout_seconds = capture(
        _number,
        execution.get("timeout_seconds"),
        "execution.timeout_seconds",
        minimum=1,
        maximum=86_400,
        integer=True,
    )
    cpu_limit = capture(_number, execution.get("cpu_limit"), "execution.cpu_limit", minimum=0.01, maximum=64)
    memory_mb = capture(
        _number,
        execution.get("memory_mb"),
        "execution.memory_mb",
        minimum=128,
        maximum=262_144,
        integer=True,
    )
    pid_limit = capture(
        _number,
        execution.get("pid_limit"),
        "execution.pid_limit",
        minimum=16,
        maximum=4096,
        integer=True,
    )
    disk_mb = capture(
        _number,
        execution.get("disk_mb"),
        "execution.disk_mb",
        minimum=64,
        maximum=1_048_576,
        integer=True,
    )
    output_limit_bytes = capture(
        _number,
        execution.get("output_limit_bytes"),
        "execution.output_limit_bytes",
        minimum=1024,
        maximum=100_000_000,
        integer=True,
    )

    constraints = capture(_mapping, root.get("constraints"), "constraints") or {}
    capture(_known_fields, constraints, "constraints", {"writable_paths", "forbidden_paths"})
    writable_values = capture(_array, constraints.get("writable_paths"), "constraints.writable_paths") or []
    forbidden_values = capture(_array, constraints.get("forbidden_paths"), "constraints.forbidden_paths") or []
    writable_paths = tuple(
        value
        for index, item in enumerate(writable_values)
        if (value := capture(_safe_path, item, f"constraints.writable_paths[{index}]")) is not None
    )
    forbidden_paths = tuple(
        value
        for index, item in enumerate(forbidden_values)
        if (value := capture(_safe_path, item, f"constraints.forbidden_paths[{index}]")) is not None
    )
    if len(writable_paths) != len(set(writable_paths)):
        errors.append("constraints.writable_paths must not contain duplicates")
    if len(forbidden_paths) != len(set(forbidden_paths)):
        errors.append("constraints.forbidden_paths must not contain duplicates")

    evaluation = capture(_mapping, root.get("evaluation"), "evaluation") or {}
    capture(_known_fields, evaluation, "evaluation", {"required_tests", "regression_command", "policy_gates"})
    required_values = capture(_array, evaluation.get("required_tests"), "evaluation.required_tests") or []
    required_tests = tuple(
        value
        for index, item in enumerate(required_values)
        if (value := capture(_string, item, f"evaluation.required_tests[{index}]", min_length=1, max_length=500))
        is not None
    )
    regression_command = capture(
        _command,
        evaluation.get("regression_command"),
        "evaluation.regression_command",
        nullable=True,
    )
    policy_values = capture(_array, evaluation.get("policy_gates"), "evaluation.policy_gates") or []
    policy_gates = tuple(
        value
        for index, item in enumerate(policy_values)
        if (value := capture(_string, item, f"evaluation.policy_gates[{index}]", min_length=2, max_length=128))
        is not None
    )
    for index, policy in enumerate(policy_gates):
        if not _POLICY_RE.fullmatch(policy):
            errors.append(f"evaluation.policy_gates[{index}] has an invalid identifier")

    if errors:
        raise ManifestValidationError(errors)

    canonical = json.dumps(root, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    revision = hashlib.sha256(canonical).hexdigest()
    assert isinstance(schema_version, int)
    assert isinstance(manifest_id, str)
    assert isinstance(title, str)
    assert isinstance(repository_url, str)
    assert isinstance(base_commit, str)
    assert isinstance(statement, str)
    assert isinstance(image, str)
    assert isinstance(network_during_setup, bool)
    assert isinstance(test_command, str)
    assert isinstance(timeout_seconds, int)
    assert isinstance(cpu_limit, (int, float))
    assert isinstance(memory_mb, int)
    assert isinstance(pid_limit, int)
    assert isinstance(disk_mb, int)
    assert isinstance(output_limit_bytes, int)
    return TaskManifest(
        schema_version=schema_version,
        id=manifest_id,
        title=title,
        repository=RepositorySpec(url=repository_url, base_commit=base_commit),
        task=TaskSpec(statement=statement, source_issue_url=source_issue_url),
        environment=EnvironmentSpec(
            image=image,
            setup_command=setup_command,
            network_during_setup=network_during_setup,
        ),
        execution=ExecutionSpec(
            test_command=test_command,
            timeout_seconds=timeout_seconds,
            cpu_limit=float(cpu_limit),
            memory_mb=memory_mb,
            pid_limit=pid_limit,
            disk_mb=disk_mb,
            output_limit_bytes=output_limit_bytes,
        ),
        constraints=ConstraintSpec(
            writable_paths=writable_paths,
            forbidden_paths=forbidden_paths,
        ),
        evaluation=EvaluationSpec(
            required_tests=required_tests,
            regression_command=regression_command,
            policy_gates=policy_gates,
        ),
        revision_sha256=revision,
    )
