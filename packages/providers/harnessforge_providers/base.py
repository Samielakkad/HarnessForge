from __future__ import annotations

from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol


class ProviderEventType(StrEnum):
    REASONING_SUMMARY = "reasoning_summary"
    ASSISTANT_TEXT = "assistant_text"
    TOOL_CALL = "tool_call"
    USAGE = "usage"
    COMPLETION = "completion"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class ProviderUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    reasoning_tokens: int | None = None
    cached_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class ProviderEvent:
    type: ProviderEventType
    payload: Mapping[str, Any] = field(default_factory=dict)
    tool_call_id: str | None = None
    usage: ProviderUsage | None = None
    retryable: bool | None = None


@dataclass(frozen=True, slots=True)
class ProviderRequest:
    messages: Sequence[Mapping[str, Any]]
    tools: Sequence[Mapping[str, Any]]
    settings: Mapping[str, Any]
    provider_label: str
    model_label: str
    timeout_seconds: int


class Provider(Protocol):
    def stream(self, request: ProviderRequest) -> AsyncIterator[ProviderEvent]: ...
