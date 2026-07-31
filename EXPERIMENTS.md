# HarnessForge Experiments

Experiments are registered before execution. Development and holdout task sets never share tuning results.

## EXP-000: Deterministic fixture control

- Date: 2026-07-26
- Status: planned
- Hypothesis: the scripted fake provider produces the expected patch and passes the deterministic fixture with zero retries, zero policy violations, and identical event semantics across supported platforms.
- Baseline: `baseline-v1`
- Variant: none; this is an infrastructure control.
- Task set: `fixtures/parser-regression@1`
- Repeats: 3
- Environment: application revision pending; fixture commit and image digest pending.
- Raw results: pending.
- Aggregate results: pending.
- Failure distribution: pending.
- Decision: pending.

## EXP-001: Verification-required policy

- Date: 2026-07-26
- Status: planned
- Hypothesis: requiring a declared-test tool call before completion reduces premature completion without increasing policy violations on the development task set.
- Baseline: `baseline-v1`
- Variant: `verify-required-v1`
- Task set: versioned development set, at least 10 tasks before release-candidate evaluation.
- Repeats: 3 when provider nondeterminism and budget allow.
- Environment: pending.
- Raw results: pending.
- Aggregate results: pending.
- Failure distribution: pending.
- Decision: pending.

