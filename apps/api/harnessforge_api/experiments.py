from __future__ import annotations

import random
from typing import Any

from harnessforge_domain import ExperimentStatus, RunState

from .coordinator import RunCoordinator
from .store import Store


async def execute_experiment(
    experiment_id: str,
    *,
    store: Store,
    coordinator: RunCoordinator,
) -> None:
    experiment = store.get_experiment(experiment_id)
    if experiment is None:
        raise KeyError(experiment_id)
    if experiment.status not in {ExperimentStatus.DRAFT, ExperimentStatus.QUEUED}:
        raise ValueError(f"experiment in state {experiment.status.value!r} cannot execute")
    task_keys = store.experiment_task_keys(experiment_id)
    harness_ids = (experiment.baseline_harness_id, *experiment.variant_harness_ids)
    jobs = [
        (repeat, task_key, harness_id)
        for repeat in range(experiment.repeat_count)
        for task_key in task_keys
        for harness_id in harness_ids
    ]
    random.Random(experiment.random_seed).shuffle(jobs)
    run_ids = list(experiment.run_ids)
    store.update_experiment(
        experiment_id,
        status=ExperimentStatus.RUNNING,
        run_ids=tuple(run_ids),
    )
    try:
        for _repeat, task_key, harness_id in jobs:
            task = store.get_task(task_key)
            harness = store.get_harness(harness_id)
            if task is None or harness is None:
                raise RuntimeError("experiment references missing immutable input")
            run = store.create_run(task, harness)
            run_ids.append(run.id)
            store.update_experiment(
                experiment_id,
                status=ExperimentStatus.RUNNING,
                run_ids=tuple(run_ids),
            )
            await coordinator.start(run.id)
            await coordinator.wait(run.id)
        store.update_experiment(
            experiment_id,
            status=ExperimentStatus.COMPLETED,
            run_ids=tuple(run_ids),
        )
    except Exception:
        store.update_experiment(
            experiment_id,
            status=ExperimentStatus.FAILED,
            run_ids=tuple(run_ids),
        )
        raise


def experiment_report(experiment_id: str, store: Store) -> dict[str, Any]:
    experiment = store.get_experiment(experiment_id)
    if experiment is None:
        raise KeyError(experiment_id)
    raw_runs: list[dict[str, Any]] = []
    success_by_harness: dict[str, list[bool]] = {}
    for run_id in experiment.run_ids:
        run = store.get_run(run_id)
        if run is None:
            continue
        evaluation = store.get_evaluation(run_id)
        passed = bool(evaluation and evaluation.passed and run.state == RunState.COMPLETED)
        success_by_harness.setdefault(run.harness_config_id, []).append(passed)
        raw_runs.append(
            {
                "run_id": run.id,
                "task_manifest_id": run.task_manifest_id,
                "task_revision": run.task_revision,
                "base_commit": run.base_commit,
                "harness_config_id": run.harness_config_id,
                "harness_version": run.harness_version,
                "state": run.state.value,
                "passed": passed,
                "termination_reason": run.termination_reason,
                "evaluation_id": evaluation.id if evaluation else None,
                "metrics": dict(evaluation.metrics) if evaluation else {},
                "failure_categories": (
                    [category.value for category in evaluation.failure_categories]
                    if evaluation
                    else []
                ),
            }
        )
    aggregates = {
        harness_id: {
            "sample_size": len(outcomes),
            "successes": sum(outcomes),
            "success_rate": sum(outcomes) / len(outcomes) if outcomes else None,
        }
        for harness_id, outcomes in success_by_harness.items()
    }
    return {
        "schema_version": 1,
        "experiment": {
            "id": experiment.id,
            "hypothesis": experiment.hypothesis,
            "baseline_harness_id": experiment.baseline_harness_id,
            "variant_harness_ids": list(experiment.variant_harness_ids),
            "task_keys": list(experiment.task_manifest_ids),
            "repeat_count": experiment.repeat_count,
            "random_seed": experiment.random_seed,
            "set_kind": "development" if experiment.development_set else "holdout",
            "status": experiment.status.value,
            "decision": experiment.decision.value,
            "created_at": experiment.created_at.isoformat(),
        },
        "aggregates": aggregates,
        "failure_distribution": _failure_distribution(raw_runs),
        "raw_runs": raw_runs,
        "caveats": [
            "Success rates are descriptive; no confidence interval is reported for tiny samples.",
            "Infrastructure failures remain in raw results and are not counted as agent success.",
            "Development and holdout reports must not be combined for tuning decisions.",
        ],
    }


def report_markdown(report: dict[str, Any]) -> str:
    experiment = report["experiment"]
    aggregates = report["aggregates"]
    lines = [
        f"# Experiment {experiment['id']}",
        "",
        f"**Hypothesis:** {experiment['hypothesis']}",
        "",
        f"Set: **{experiment['set_kind']}**  ",
        f"Status: **{experiment['status']}**  ",
        f"Repeats: **{experiment['repeat_count']}**  ",
        f"Random seed: **{experiment['random_seed']}**",
        "",
        "## Aggregate Results",
        "",
        "| Harness | Sample size | Successes | Success rate |",
        "| --- | ---: | ---: | ---: |",
    ]
    for harness_id, values in aggregates.items():
        rate = values["success_rate"]
        rate_text = "n/a" if rate is None else f"{rate:.1%}"
        lines.append(
            f"| `{harness_id}` | {values['sample_size']} | {values['successes']} | {rate_text} |"
        )
    lines.extend(
        (
            "",
            "## Raw Runs",
            "",
            "| Run | Task | Harness | State | Passed |",
            "| --- | --- | --- | --- | --- |",
        )
    )
    for run in report["raw_runs"]:
        lines.append(
            f"| `{run['run_id']}` | `{run['task_manifest_id']}` | "
            f"`{run['harness_config_id']}` | {run['state']} | {run['passed']} |"
        )
    lines.extend(("", "## Failure Distribution", ""))
    distribution = report["failure_distribution"]
    lines.extend(
        (f"- {category}: {count}" for category, count in distribution.items())
        if distribution
        else ("- No evaluator-classified failures.",)
    )
    lines.extend(("", "## Caveats", ""))
    lines.extend(f"- {caveat}" for caveat in report["caveats"])
    return "\n".join(lines) + "\n"


def _failure_distribution(raw_runs: list[dict[str, Any]]) -> dict[str, int]:
    distribution: dict[str, int] = {}
    for run in raw_runs:
        for category in run["failure_categories"]:
            distribution[category] = distribution.get(category, 0) + 1
    return distribution
