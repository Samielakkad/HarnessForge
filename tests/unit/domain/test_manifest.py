from __future__ import annotations

from copy import deepcopy

import pytest
from harnessforge_domain import ManifestValidationError, parse_task_manifest


def test_valid_manifest_is_normalized_and_hashed(valid_manifest_data: dict[str, object]) -> None:
    manifest = parse_task_manifest(valid_manifest_data)

    assert manifest.schema_version == 1
    assert manifest.repository.url == "https://github.com/harnessforge/fixture-parser"
    assert manifest.repository.base_commit == "a" * 40
    assert len(manifest.revision_sha256) == 64
    assert manifest.constraints.writable_paths == ("src", "tests")


def test_manifest_revision_is_order_independent(valid_manifest_data: dict[str, object]) -> None:
    first = parse_task_manifest(valid_manifest_data)
    reordered = dict(reversed(list(valid_manifest_data.items())))

    assert parse_task_manifest(reordered).revision_sha256 == first.revision_sha256


@pytest.mark.parametrize(
    ("path", "value", "expected"),
    [
        (("repository", "base_commit"), "abc123", "exact lowercase 40-character SHA"),
        (("execution", "timeout_seconds"), 0, "must be between 1 and 86400"),
        (("constraints", "writable_paths"), ["../host"], "must not traverse"),
        (("constraints", "forbidden_paths"), ["C:/Users/secrets"], "must be relative"),
        (("execution", "test_command"), "bad\x00command", "must not contain NUL"),
        (("environment", "image"), "python:latest", "immutable sha256 digest"),
    ],
)
def test_manifest_rejects_unsafe_or_unbounded_values(
    valid_manifest_data: dict[str, object],
    path: tuple[str, str],
    value: object,
    expected: str,
) -> None:
    data = deepcopy(valid_manifest_data)
    section = data[path[0]]
    assert isinstance(section, dict)
    section[path[1]] = value

    with pytest.raises(ManifestValidationError, match=expected):
        parse_task_manifest(data)


def test_manifest_collects_multiple_actionable_errors(
    valid_manifest_data: dict[str, object],
) -> None:
    data = deepcopy(valid_manifest_data)
    repository = data["repository"]
    execution = data["execution"]
    assert isinstance(repository, dict)
    assert isinstance(execution, dict)
    repository["base_commit"] = "main"
    execution["memory_mb"] = 1

    with pytest.raises(ManifestValidationError) as captured:
        parse_task_manifest(data)

    assert len(captured.value.errors) == 2
    assert "repository.base_commit" in captured.value.errors[0]
    assert "execution.memory_mb" in captured.value.errors[1]


def test_manifest_rejects_schema_drift(valid_manifest_data: dict[str, object]) -> None:
    data = deepcopy(valid_manifest_data)
    data["future_field"] = True

    with pytest.raises(ManifestValidationError, match="unknown fields: future_field"):
        parse_task_manifest(data)
