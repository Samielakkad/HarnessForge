# Provider Integration

Providers implement the normalized streaming contract in `packages/providers`. The harness owns messages, typed tool declarations, budgets, cancellation, retry classification, and trace persistence; provider labels are metadata and never capability assumptions.

The deterministic fake provider is required for unit tests, integration tests, CI, and reproducible demos. It scripts ordered reasoning summaries, messages, tool calls, usage, completion, and error events without network access or credentials.

The optional OpenAI Responses adapter reads `OPENAI_API_KEY` only in the trusted API process. The selected harness must use provider label `openai` and carries the explicit model label, so experiments can pin and compare a model without hardcoding one in the adapter. The adapter preserves function call IDs across turns, converts only allowlisted model settings, classifies retryable errors, and exposes usage only when supplied. Provider exception bodies are never persisted. Install it with `pip install -e '.[openai]'`.

The adapter is opt-in. CI, the deterministic demo, and default local runs continue to use the fake provider and never require credentials or a paid request. Live smoke tests must remain under the `real_provider` marker.
