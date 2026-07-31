# HarnessForge Experiment Notes

## 2026-07-26

- The product must privilege inspectable dimensions over a single score. The initial reports will show correctness, regressions, policy, runtime, usage, tool calls, patch size, and interventions as separate fields.
- Infrastructure failures must not count as agent failures. The evaluator and report schema will carry separate `agent_failure` and `infrastructure_failure` classifications.
- The first fixture should be small enough to inspect manually but still require read, search, edit, test, diff, and structured completion events.
- Docker is absent in the current environment. Runner policy and negative tests can be implemented using an injectable command adapter; daemon-backed checks remain pending until the runtime is available.
- Built-in image generation was unavailable, so no synthetic concept art was used. The implemented operational UI has real desktop/mobile browser screenshots and Playwright overflow checks.
- The deterministic local fixture now completes through the actual provider/tool/evaluator/persistence/API path. It produced five tool calls, a passing declared test run, a unified diff artifact, and no policy violations in integration tests.
- The local host executor is limited to the embedded trusted fixture. General repository execution must route through the Docker adapter and fail closed when Docker is unavailable.
- The public SWE-bench Lite catalog is pinned at 10 development and 3 sealed holdout tasks with three harness configurations. It is deliberately labeled unexecuted until Docker and one explicitly configured provider are available.
