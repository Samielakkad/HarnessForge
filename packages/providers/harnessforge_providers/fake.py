from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass

from .base import ProviderEvent, ProviderRequest


@dataclass(slots=True)
class ScriptedFakeProvider:
    events: Sequence[ProviderEvent]
    delay_seconds: float = 0
    provider_label: str = "fake"
    model_label: str = "scripted-v1"

    async def stream(self, request: ProviderRequest) -> AsyncIterator[ProviderEvent]:
        del request
        for event in self.events:
            if self.delay_seconds:
                await asyncio.sleep(self.delay_seconds)
            yield event

