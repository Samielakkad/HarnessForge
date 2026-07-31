from __future__ import annotations

from dataclasses import replace

from .models import Run, RunState, utc_now


class InvalidRunTransition(ValueError):
    def __init__(self, current: RunState, target: RunState) -> None:
        super().__init__(f"cannot transition run from {current.value!r} to {target.value!r}")
        self.current = current
        self.target = target


_ACTIVE_TERMINAL_TARGETS = {
    RunState.FAILED,
    RunState.TIMED_OUT,
    RunState.POLICY_BLOCKED,
}

_TRANSITIONS: dict[RunState, set[RunState]] = {
    RunState.CREATED: {RunState.PREPARING, RunState.CANCELLING, *_ACTIVE_TERMINAL_TARGETS},
    RunState.PREPARING: {RunState.READY, RunState.CANCELLING, *_ACTIVE_TERMINAL_TARGETS},
    RunState.READY: {RunState.RUNNING, RunState.CANCELLING, *_ACTIVE_TERMINAL_TARGETS},
    RunState.RUNNING: {RunState.EVALUATING, RunState.CANCELLING, *_ACTIVE_TERMINAL_TARGETS},
    RunState.EVALUATING: {RunState.COMPLETED, RunState.CANCELLING, *_ACTIVE_TERMINAL_TARGETS},
    RunState.CANCELLING: {
        RunState.CANCELLED,
        RunState.FAILED,
        RunState.TIMED_OUT,
        RunState.POLICY_BLOCKED,
    },
    RunState.COMPLETED: set(),
    RunState.CANCELLED: set(),
    RunState.FAILED: set(),
    RunState.TIMED_OUT: set(),
    RunState.POLICY_BLOCKED: set(),
}


def transition_run(run: Run, target: RunState, reason: str | None = None) -> Run:
    """Return a transitioned run; repeating the current state is idempotent."""

    if target == run.state:
        return run
    if target not in _TRANSITIONS[run.state]:
        raise InvalidRunTransition(run.state, target)

    now = utc_now()
    started_at = run.started_at
    if target == RunState.RUNNING and started_at is None:
        started_at = now

    finished_at = now if target.is_terminal else run.finished_at
    return replace(
        run,
        state=target,
        started_at=started_at,
        finished_at=finished_at,
        termination_reason=reason if target.is_terminal else run.termination_reason,
    )

