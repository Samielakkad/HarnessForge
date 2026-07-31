from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

from harnessforge_domain.models import (
    Artifact,
    ArtifactProvenance,
    ArtifactRetention,
    new_id,
)


class ArtifactIntegrityError(RuntimeError):
    pass


class ContentAddressedArtifactStore:
    def __init__(self, root: Path, *, max_bytes: int = 100_000_000) -> None:
        self.root = root.resolve()
        self.max_bytes = max_bytes
        self.root.mkdir(parents=True, exist_ok=True)

    def put(
        self,
        content: bytes,
        *,
        media_type: str,
        source: str,
        run_id: str | None = None,
        event_sequence: int | None = None,
        retention: ArtifactRetention = ArtifactRetention.RUN,
    ) -> Artifact:
        if len(content) > self.max_bytes:
            raise ValueError(f"artifact exceeds {self.max_bytes} byte limit")
        digest = hashlib.sha256(content).hexdigest()
        storage_key = f"sha256/{digest[:2]}/{digest}"
        destination = self.root / Path(storage_key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists():
            file_descriptor, temporary_name = tempfile.mkstemp(
                dir=destination.parent,
                prefix=f".{digest}.",
                suffix=".tmp",
            )
            try:
                with os.fdopen(file_descriptor, "wb") as temporary:
                    temporary.write(content)
                    temporary.flush()
                    os.fsync(temporary.fileno())
                os.replace(temporary_name, destination)
            finally:
                if os.path.exists(temporary_name):
                    os.unlink(temporary_name)
        return Artifact(
            id=new_id(),
            sha256=digest,
            media_type=media_type,
            size_bytes=len(content),
            storage_key=storage_key,
            provenance=ArtifactProvenance(
                run_id=run_id,
                event_sequence=event_sequence,
                source=source,
            ),
            retention=retention,
        )

    def read(self, artifact: Artifact) -> bytes:
        path = (self.root / artifact.storage_key).resolve()
        if not path.is_relative_to(self.root):
            raise ArtifactIntegrityError("artifact path escapes configured root")
        content = path.read_bytes()
        if len(content) != artifact.size_bytes:
            raise ArtifactIntegrityError("artifact size does not match metadata")
        digest = hashlib.sha256(content).hexdigest()
        if digest != artifact.sha256:
            raise ArtifactIntegrityError("artifact digest does not match metadata")
        return content

