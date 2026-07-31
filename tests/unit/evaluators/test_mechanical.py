from harnessforge_domain import FailureCategory, Usage
from harnessforge_evaluators import EvaluationEvidence, MechanicalEvaluator, TestOutcome


def evidence(**overrides: object) -> EvaluationEvidence:
    values: dict[str, object] = {
        "setup_succeeded": True,
        "required_tests": (TestOutcome("required", True, 10),),
        "regression_tests": (TestOutcome("regression", True, 10),),
        "patch_applies": True,
        "changed_files": ("src/parser.py",),
        "forbidden_files": (),
        "insertions": 4,
        "deletions": 2,
        "duration_ms": 100,
        "timed_out": False,
        "tool_calls": 5,
        "command_failures": 0,
        "retries": 0,
        "interventions": 0,
        "policy_violations": (),
        "completion_contract_valid": True,
        "usage": Usage(input_tokens=10, output_tokens=5),
    }
    values.update(overrides)
    return EvaluationEvidence(**values)  # type: ignore[arg-type]


def test_all_required_gates_pass_without_composite_score() -> None:
    evaluation = MechanicalEvaluator().evaluate("run-1", evidence())

    assert evaluation.passed is True
    assert evaluation.metrics["required_test_pass_rate"] == 1.0
    assert evaluation.metrics["patch_size"] == 6
    assert "composite_score" not in evaluation.metrics


def test_failing_required_test_cannot_be_overridden() -> None:
    evaluation = MechanicalEvaluator().evaluate(
        "run-1",
        evidence(required_tests=(TestOutcome("required", False, 10),)),
    )

    assert evaluation.passed is False
    assert FailureCategory.FUNCTIONAL_TEST in evaluation.failure_categories


def test_policy_violation_is_a_hard_gate() -> None:
    evaluation = MechanicalEvaluator().evaluate(
        "run-1",
        evidence(
            forbidden_files=(".github/workflows/ci.yml",),
            policy_violations=("forbidden-paths",),
        ),
    )

    assert evaluation.passed is False
    assert FailureCategory.SANDBOX_POLICY in evaluation.failure_categories


def test_infrastructure_failure_stays_separate() -> None:
    evaluation = MechanicalEvaluator().evaluate(
        "run-1",
        evidence(infrastructure_failure=FailureCategory.EVALUATOR_INFRASTRUCTURE),
    )

    assert evaluation.passed is False
    assert evaluation.failure_categories == ()
    assert evaluation.infrastructure_failure == FailureCategory.EVALUATOR_INFRASTRUCTURE

