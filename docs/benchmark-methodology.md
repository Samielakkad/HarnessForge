# Benchmark Methodology

## Purpose

HarnessForge compares harness designs while holding the model label, task snapshot, budgets, evaluator, and environment constant. It reports evidence dimensions individually so a gain in one dimension cannot conceal a regression or policy violation.

## Task lifecycle

Every task has a versioned manifest and exact 40-character base SHA. Public development tasks are used for iteration. Holdout bundles are externally supplied or isolated from the agent and tuning process. Reference patches, hidden tests, and evaluator-only files never enter the agent workspace. Published holdout tasks are rotated by release.

## Experiment protocol

1. Register a falsifiable hypothesis before viewing outcomes.
2. Pin the application revision, harness versions, provider/model label, manifest revision, base SHA, image digest, evaluator versions, and budgets.
3. Change one coherent factor or declare a multifactor design.
4. Pair baseline and variant on identical snapshots.
5. Randomize run order using a recorded seed where practical.
6. Repeat nondeterministic runs and report the repeat count.
7. Preserve every individual result, including failures and infrastructure exclusions.
8. Classify failures using the versioned taxonomy.
9. Reject variants that weaken required tests, regression gates, or safety policy.
10. Record `keep`, `revert`, `refine`, or `inconclusive` with supporting evidence.

## Measurements

Primary fields are setup success; required-test pass rate; regression-test pass rate; build, lint, and type status; patch validity; forbidden modifications; changed files; insertions/deletions; runtime; termination; tool calls by tool/outcome; command failures and retries; intervention count; provider-supplied input/output/reasoning/cached usage; policy violations; and final contract validity.

Infrastructure failures are reported separately and excluded only with a reason. Exclusion never converts a run into a success. Usage cost is optional and calculated from a user-supplied, versioned pricing file; no unstable provider price is hardcoded.

## Aggregation

Reports show sample size and individual task outcomes before aggregates. Paired success deltas, medians, ranges, and failure distributions are always available. Bootstrap confidence intervals may be shown when the sample is large enough to be meaningful. Tiny samples are labeled descriptive evidence, not statistical proof. Pareto views compare correctness against runtime, usage, and intervention without inventing an opaque optimum.

## Acceptance rule

A variant is eligible to keep only when it improves the registered target metric, does not degrade required correctness/regression gates, introduces no additional policy violations, and has enough repeated or task-level evidence to justify the decision. Holdout outcomes are evaluated once per release decision and are not used for further tuning in the same cycle.

