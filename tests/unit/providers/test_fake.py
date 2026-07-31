from __future__ import annotations

import pytest
from harnessforge_providers import (
    ProviderEvent,
    ProviderEventType,
    ProviderRequest,
    ScriptedFakeProvider,
)


@pytest.mark.asyncio
async def test_fake_provider_preserves_script_order() -> None:
    expected = (
        ProviderEvent(ProviderEventType.REASONING_SUMMARY, {"text": "inspect parser"}),
        ProviderEvent(
            ProviderEventType.TOOL_CALL,
            {"name": "read_file", "arguments": {"path": "parser.py"}},
            tool_call_id="call-1",
        ),
        ProviderEvent(ProviderEventType.COMPLETION, {"summary": "done"}),
    )
    provider = ScriptedFakeProvider(expected)
    request = ProviderRequest(
        messages=(),
        tools=(),
        settings={},
        provider_label="fake",
        model_label="scripted-v1",
        timeout_seconds=30,
    )

    actual = [event async for event in provider.stream(request)]

    assert actual == list(expected)
