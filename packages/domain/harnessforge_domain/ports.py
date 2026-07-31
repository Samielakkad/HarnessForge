from __future__ import annotations

from collections.abc import AsyncIterator, Mapping, Sequence
from typing import Any, Protocol

from .models import Artifact, Evaluation, Run, RunEvent


class RunRepository(Protocol):
    def add(self, run: Run) -> None: ...

    def get(self, run_id: str) -> Run | None: ...

    def save(self, run: Run) -> None: ...

    def list_active(self) -> Sequence[Run]: ...


class EventRepository(Protocol):
    def append(self, event: RunEvent) -> None: ...

    def list_after(self, run_id: str, sequence: int) -> Sequence[RunEvent]: ...


class ArtifactStore(Protocol):
    def put(
        self,
        content: bytes,
        *,
        media_type: str,
        source: str,
        run_id: str | None,
        event_sequence: int | None,
    ) -> Artifact: ...

    def read(self, artifact: Artifact) -> bytes: ...


class ProviderStream(Protocol):
    def stream(
        self,
        *,
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]],
        settings: Mapping[str, Any],
    ) -> AsyncIterator[Any]: ...


class Evaluator(Protocol):
    def evaluate(self, run: Run, evidence: Mapping[str, Any]) -> Evaluation: ...

