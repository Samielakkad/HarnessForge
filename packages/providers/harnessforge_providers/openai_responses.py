from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator, Mapping, Sequence
from importlib import import_module
from typing import Any

from .base import ProviderEvent, ProviderEventType, ProviderRequest, ProviderUsage

_ALLOWED_SETTINGS = {
    "include",
    "max_output_tokens",
    "parallel_tool_calls",
    "reasoning",
    "service_tier",
    "store",
    "temperature",
    "text",
    "tool_choice",
    "top_logprobs",
    "top_p",
    "truncation",
}


class OpenAIResponsesProvider:
    """Optional OpenAI Responses adapter with no import-time SDK dependency."""

    def __init__(self, client: Any) -> None:
        self._client = client

    @classmethod
    def from_env(cls) -> OpenAIResponsesProvider:
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is required for the OpenAI provider")
        try:
            async_openai = import_module("openai").AsyncOpenAI
        except ImportError as error:
            raise RuntimeError(
                "Install HarnessForge with the 'openai' extra to use this provider"
            ) from error
        return cls(async_openai(api_key=api_key))

    async def stream(self, request: ProviderRequest) -> AsyncIterator[ProviderEvent]:
        if not request.model_label:
            yield _error("OPENAI_MODEL must select an explicit model", retryable=False)
            return
        settings = {
            key: value for key, value in request.settings.items() if key in _ALLOWED_SETTINGS
        }
        try:
            stream = await self._client.responses.create(
                model=request.model_label,
                input=_responses_input(request.messages),
                tools=_responses_tools(request.tools),
                stream=True,
                timeout=request.timeout_seconds,
                **settings,
            )
            async for event in stream:
                normalized = _normalize_event(event)
                if normalized is not None:
                    yield normalized
        except Exception as error:
            yield _error(_safe_error_message(error), retryable=_is_retryable(error))


def _responses_input(messages: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    items: list[Mapping[str, Any]] = []
    for message in messages:
        role = message.get("role")
        if role in {"developer", "user", "assistant"} and "content" in message:
            items.append({"role": role, "content": message["content"]})
        elif role == "assistant" and isinstance(message.get("tool_call_id"), str):
            items.append(
                {
                    "type": "function_call",
                    "call_id": message["tool_call_id"],
                    "name": message.get("name", ""),
                    "arguments": json.dumps(message.get("arguments", {}), sort_keys=True),
                }
            )
        elif role == "tool" and isinstance(message.get("tool_call_id"), str):
            items.append(
                {
                    "type": "function_call_output",
                    "call_id": message["tool_call_id"],
                    "output": json.dumps(message.get("content", {}), sort_keys=True),
                }
            )
    return items


def _responses_tools(tools: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return [
        {
            "type": "function",
            "name": tool["name"],
            "description": tool.get("description", ""),
            "parameters": tool.get("parameters", {}),
            "strict": True,
        }
        for tool in tools
    ]


def _normalize_event(event: Any) -> ProviderEvent | None:
    event_type = _get(event, "type")
    if event_type == "response.output_text.delta":
        return ProviderEvent(ProviderEventType.ASSISTANT_TEXT, {"text": _get(event, "delta", "")})
    if event_type in {
        "response.reasoning_summary_text.delta",
        "response.reasoning_summary_text.done",
    }:
        text = _get(event, "delta") or _get(event, "text", "")
        return ProviderEvent(ProviderEventType.REASONING_SUMMARY, {"text": text})
    if event_type == "response.output_item.done":
        item = _get(event, "item", {})
        if _get(item, "type") != "function_call":
            return None
        arguments = _get(item, "arguments", "{}")
        try:
            parsed = json.loads(arguments) if isinstance(arguments, str) else arguments
        except json.JSONDecodeError:
            parsed = arguments
        return ProviderEvent(
            ProviderEventType.TOOL_CALL,
            {"name": _get(item, "name"), "arguments": parsed},
            tool_call_id=_get(item, "call_id"),
        )
    if event_type == "response.completed":
        response = _get(event, "response", {})
        usage = _get(response, "usage")
        if usage is not None:
            return ProviderEvent(
                ProviderEventType.USAGE,
                _usage_payload(usage),
                usage=ProviderUsage(
                    input_tokens=_get(usage, "input_tokens"),
                    output_tokens=_get(usage, "output_tokens"),
                    reasoning_tokens=_get(_get(usage, "output_tokens_details", {}), "reasoning_tokens"),
                    cached_tokens=_get(_get(usage, "input_tokens_details", {}), "cached_tokens"),
                ),
            )
        return ProviderEvent(ProviderEventType.COMPLETION, {"status": "completed"})
    if event_type in {"response.failed", "response.incomplete", "error"}:
        return _error("OpenAI response did not complete", retryable=event_type != "response.failed")
    return None


def _usage_payload(usage: Any) -> Mapping[str, Any]:
    return {
        "input_tokens": _get(usage, "input_tokens"),
        "output_tokens": _get(usage, "output_tokens"),
        "reasoning_tokens": _get(_get(usage, "output_tokens_details", {}), "reasoning_tokens"),
        "cached_tokens": _get(_get(usage, "input_tokens_details", {}), "cached_tokens"),
    }


def _get(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, Mapping):
        return value.get(key, default)
    return getattr(value, key, default)


def _safe_error_message(error: Exception) -> str:
    status = getattr(error, "status_code", None)
    return f"OpenAI request failed{f' with HTTP {status}' if isinstance(status, int) else ''}"


def _is_retryable(error: Exception) -> bool:
    status = getattr(error, "status_code", None)
    return status in {408, 409, 429} or (isinstance(status, int) and status >= 500)


def _error(message: str, *, retryable: bool) -> ProviderEvent:
    return ProviderEvent(
        ProviderEventType.ERROR,
        {"message": message},
        retryable=retryable,
    )
