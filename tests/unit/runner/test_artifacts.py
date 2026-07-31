from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from harnessforge_runner import ArtifactIntegrityError, ContentAddressedArtifactStore


def test_artifact_store_is_content_addressed_and_verifies_reads(tmp_path: Path) -> None:
    store = ContentAddressedArtifactStore(tmp_path)

    first = store.put(b"evidence", media_type="text/plain", source="test")
    second = store.put(b"evidence", media_type="text/plain", source="test")

    assert first.sha256 == second.sha256
    assert first.storage_key == second.storage_key
    assert first.id != second.id
    assert store.read(first) == b"evidence"


def test_artifact_store_rejects_oversized_content(tmp_path: Path) -> None:
    store = ContentAddressedArtifactStore(tmp_path, max_bytes=4)

    with pytest.raises(ValueError, match="exceeds"):
        store.put(b"12345", media_type="text/plain", source="test")


def test_artifact_read_rejects_escape(tmp_path: Path) -> None:
    store = ContentAddressedArtifactStore(tmp_path)
    artifact = store.put(b"safe", media_type="text/plain", source="test")
    escaped = replace(artifact, storage_key="../outside")

    with pytest.raises(ArtifactIntegrityError, match="escapes"):
        store.read(escaped)
