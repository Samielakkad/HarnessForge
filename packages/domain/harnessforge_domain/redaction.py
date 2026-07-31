from __future__ import annotations

import re
from dataclasses import dataclass
from re import Pattern


@dataclass(frozen=True, slots=True)
class RedactionResult:
    text: str
    applied: bool
    rules: tuple[str, ...]


_DEFAULT_PATTERNS: tuple[tuple[str, str], ...] = (
    ("github_token", r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,255}|github_pat_[A-Za-z0-9_]{20,255})\b"),
    ("openai_key", r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,255}\b"),
    ("bearer_token", r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{16,}=*"),
    ("private_key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
)


class Redactor:
    def __init__(
        self,
        *,
        literals: tuple[str, ...] = (),
        patterns: tuple[tuple[str, str], ...] = (),
        include_defaults: bool = True,
    ) -> None:
        self._literal_rules = tuple(
            (f"literal_{index + 1}", literal)
            for index, literal in enumerate(literals)
            if literal
        )
        source_patterns = (*_DEFAULT_PATTERNS, *patterns) if include_defaults else patterns
        self._patterns: tuple[tuple[str, Pattern[str]], ...] = tuple(
            (name, re.compile(pattern)) for name, pattern in source_patterns
        )

    def redact(self, value: str) -> RedactionResult:
        text = value
        applied: list[str] = []
        for name, literal in self._literal_rules:
            if literal in text:
                text = text.replace(literal, f"[REDACTED:{name}]")
                applied.append(name)
        for name, pattern in self._patterns:
            text, count = pattern.subn(f"[REDACTED:{name}]", text)
            if count:
                applied.append(name)
        ordered = tuple(dict.fromkeys(applied))
        return RedactionResult(text=text, applied=bool(ordered), rules=ordered)
