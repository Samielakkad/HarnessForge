from __future__ import annotations

from dataclasses import replace

import pytest
from harnessforge_domain import InvalidRunTransition, Run, RunState, transition_run


def make_run() -> Run:
    return Run(
        id="run-1",
        task_manifest_id="task-1",
        task_revision="revision-1",
        harness_config_id="harness-1",
        harness_version="1",
        repository_snapshot_id="snapshot-1",
        base_commit="a" * 40,
    )


def test_happy_path_sets_started_and_finished_times() -> None:
    run = make_run()
    for state in (
        RunState.PREPARING,
        RunState.READY,
        RunState.RUNNING,
        RunState.EVALUATING,
        RunState.COMPLETED,
    ):
        run = transition_run(run, state)

    assert run.state == RunState.COMPLETED
    assert run.started_at is not None
    assert run.finished_at is not None


def test_same_transition_is_idempotent() -> None:
    run = transition_run(make_run(), RunState.PREPARING)

    assert transition_run(run, RunState.PREPARING) is run


def test_terminal_state_cannot_be_reactivated() -> None:
    failed = transition_run(make_run(), RunState.FAILED, "setup failed")

    with pytest.raises(InvalidRunTransition):
        transition_run(failed, RunState.PREPARING)


def test_active_state_can_cancel() -> None:
    run = replace(make_run(), state=RunState.RUNNING)
    cancelling = transition_run(run, RunState.CANCELLING)
    cancelled = transition_run(cancelling, RunState.CANCELLED, "user requested")

    assert cancelled.state == RunState.CANCELLED
    assert cancelled.termination_reason == "user requested"
