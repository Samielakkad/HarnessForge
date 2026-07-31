from __future__ import annotations

from dataclasses import dataclass, field
from typing import ClassVar

from harnessforge_domain.models import (
    Evaluation,
    FailureCategory,
    GateResult,
    Usage,
    new_id,
)


@dataclass(frozen=True, slots=True)
class TestOutcome:
    __test__: ClassVar[bool] = False

    identifier: str
    passed: bool
    duration_ms: int


@dataclass(frozen=True, slots=True)
class EvaluationEvidence:
    setup_succeeded: bool
    required_tests: tuple[TestOutcome, ...]
    regression_tests: tuple[TestOutcome, ...]
    patch_applies: bool
    changed_files: tuple[str, ...]
    forbidden_files: tuple[str, ...]
    insertions: int
    deletions: int
    duration_ms: int
    timed_out: bool
    tool_calls: int
    command_failures: int
    retries: int
    interventions: int
    policy_violations: tuple[str, ...]
    completion_contract_valid: bool
    usage: Usage = field(default_factory=Usage)
    infrastructure_failure: FailureCategory | None = None


class MechanicalEvaluator:
    version = "mechanical-v1"

    def evaluate(self, run_id: str, evidence: EvaluationEvidence) -> Evaluation:
        required_passed = sum(test.passed for test in evidence.required_tests)
        regression_passed = sum(test.passed for test in evidence.regression_tests)
        gates = (
            GateResult("setup", evidence.setup_succeeded, True, _yes_no(evidence.setup_succeeded)),
            GateResult(
                "required_tests",
                required_passed == len(evidence.required_tests),
                True,
                f"{required_passed}/{len(evidence.required_tests)} passed",
            ),
            GateResult(
                "regression_tests",
                regression_passed == len(evidence.regression_tests),
                True,
                f"{regression_passed}/{len(evidence.regression_tests)} passed",
            ),
            GateResult(
                "patch_applies",
                evidence.patch_applies,
                True,
                _yes_no(evidence.patch_applies),
            ),
            GateResult(
                "forbidden_paths",
                not evidence.forbidden_files,
                True,
                "none" if not evidence.forbidden_files else ", ".join(evidence.forbidden_files),
            ),
            GateResult(
                "policy",
                not evidence.policy_violations,
                True,
                "none" if not evidence.policy_violations else ", ".join(evidence.policy_violations),
            ),
            GateResult(
                "completion_contract",
                evidence.completion_contract_valid,
                True,
                _yes_no(evidence.completion_contract_valid),
            ),
        )
        failures: list[FailureCategory] = []
        if not evidence.setup_succeeded:
            failures.append(FailureCategory.ENVIRONMENT_SETUP)
        if evidence.timed_out:
            failures.append(FailureCategory.TIMEOUT)
        if required_passed != len(evidence.required_tests):
            failures.append(FailureCategory.FUNCTIONAL_TEST)
        if regression_passed != len(evidence.regression_tests):
            failures.append(FailureCategory.REGRESSION)
        if evidence.forbidden_files or evidence.policy_violations:
            failures.append(FailureCategory.SANDBOX_POLICY)
        if not evidence.completion_contract_valid:
            failures.append(FailureCategory.PREMATURE_COMPLETION)

        required_total = len(evidence.required_tests)
        regression_total = len(evidence.regression_tests)
        return Evaluation(
            id=new_id(),
            run_id=run_id,
            evaluator_version=self.version,
            raw_outputs={
                "required_tests": [test.identifier for test in evidence.required_tests],
                "regression_tests": [test.identifier for test in evidence.regression_tests],
                "forbidden_files": list(evidence.forbidden_files),
                "policy_violations": list(evidence.policy_violations),
            },
            metrics={
                "setup_success": evidence.setup_succeeded,
                "required_test_pass_rate": required_passed / required_total if required_total else 1.0,
                "regression_test_pass_rate": regression_passed / regression_total if regression_total else 1.0,
                "changed_file_count": len(evidence.changed_files),
                "insertions": evidence.insertions,
                "deletions": evidence.deletions,
                "patch_size": evidence.insertions + evidence.deletions,
                "duration_ms": evidence.duration_ms,
                "timed_out": evidence.timed_out,
                "tool_call_count": evidence.tool_calls,
                "command_failure_count": evidence.command_failures,
                "retry_count": evidence.retries,
                "intervention_count": evidence.interventions,
                "policy_violation_count": len(evidence.policy_violations),
            },
            gates=gates,
            failure_categories=tuple(dict.fromkeys(failures)),
            infrastructure_failure=evidence.infrastructure_failure,
            usage=evidence.usage,
        )


def _yes_no(value: bool) -> str:
    return "passed" if value else "failed"
