from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

from harnessforge_domain import (
    Artifact,
    Evaluation,
    Experiment,
    ExperimentDecision,
    ExperimentStatus,
    FailureCategory,
    GateResult,
    GitHubExport,
    GitHubExportState,
    HarnessConfig,
    RepositorySnapshot,
    Run,
    RunEvent,
    RunEventType,
    RunState,
    TaskManifest,
    Usage,
    new_id,
    transition_run,
    utc_now,
)
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from .db import (
    ArtifactRecord,
    Base,
    EvaluationRecord,
    EventRecord,
    ExperimentRecord,
    GitHubExportRecord,
    HarnessRecord,
    RepositorySnapshotRecord,
    RunRecord,
    TaskRecord,
    make_engine,
)


class Store:
    def __init__(self, database_url: str) -> None:
        self.engine: Engine = make_engine(database_url)
        self.sessions: sessionmaker[Session] = sessionmaker(bind=self.engine, expire_on_commit=False)

    def initialize(self) -> None:
        Base.metadata.create_all(self.engine)
        if self.engine.dialect.name == "sqlite":
            with self.engine.begin() as connection:
                connection.execute(text("PRAGMA journal_mode=WAL"))
                connection.execute(text("PRAGMA foreign_keys=ON"))

    def ping(self) -> bool:
        with self.engine.connect() as connection:
            return bool(connection.execute(text("SELECT 1")).scalar_one() == 1)

    def put_repository_snapshot(self, snapshot: RepositorySnapshot) -> RepositorySnapshot:
        with self.sessions.begin() as session:
            existing = session.scalar(
                select(RepositorySnapshotRecord).where(
                    RepositorySnapshotRecord.base_commit == snapshot.base_commit
                )
            )
            if existing is None:
                session.add(
                    RepositorySnapshotRecord(
                        id=snapshot.id,
                        owner=snapshot.owner,
                        name=snapshot.name,
                        canonical_url=snapshot.canonical_url,
                        base_commit=snapshot.base_commit,
                        default_branch=snapshot.default_branch,
                        retrieved_at=snapshot.retrieved_at,
                        local_snapshot_sha256=snapshot.local_snapshot_sha256,
                        source_provenance_json=dict(snapshot.source_provenance),
                    )
                )
                return snapshot
            if existing.canonical_url != snapshot.canonical_url:
                raise ValueError("commit SHA is already associated with a different repository")
            return _domain_snapshot(existing)

    def list_repository_snapshots(self) -> list[RepositorySnapshot]:
        with self.sessions() as session:
            records = session.scalars(
                select(RepositorySnapshotRecord).order_by(
                    RepositorySnapshotRecord.retrieved_at.desc()
                )
            )
            return [_domain_snapshot(record) for record in records]

    def put_task(self, manifest: TaskManifest, raw: dict[str, Any]) -> TaskRecord:
        key = task_key(manifest.id, manifest.revision_sha256)
        with self.sessions.begin() as session:
            record = session.get(TaskRecord, key)
            if record is None:
                record = TaskRecord(
                    key=key,
                    manifest_id=manifest.id,
                    revision=manifest.revision_sha256,
                    title=manifest.title,
                    manifest_json=raw,
                    created_at=utc_now(),
                )
                session.add(record)
            return record

    def list_tasks(self) -> list[TaskRecord]:
        with self.sessions() as session:
            return list(session.scalars(select(TaskRecord).order_by(TaskRecord.created_at.desc())))

    def get_task(self, key: str) -> TaskRecord | None:
        with self.sessions() as session:
            return session.get(TaskRecord, key)

    def put_harness(self, harness: HarnessConfig, raw: dict[str, Any]) -> HarnessRecord:
        with self.sessions.begin() as session:
            record = session.get(HarnessRecord, harness.id)
            if record is None:
                record = HarnessRecord(
                    id=harness.id,
                    version=harness.version,
                    name=harness.name,
                    config_json=raw,
                    created_at=harness.created_at,
                )
                session.add(record)
            elif record.config_json != raw:
                raise ValueError(f"harness id {harness.id!r} already identifies different content")
            return record

    def list_harnesses(self) -> list[HarnessRecord]:
        with self.sessions() as session:
            return list(session.scalars(select(HarnessRecord).order_by(HarnessRecord.created_at.desc())))

    def get_harness(self, harness_id: str) -> HarnessRecord | None:
        with self.sessions() as session:
            return session.get(HarnessRecord, harness_id)

    def create_run(self, task: TaskRecord, harness: HarnessRecord) -> Run:
        manifest = _parse_stored_manifest(task)
        run = Run(
            id=new_id(),
            task_manifest_id=manifest.id,
            task_revision=manifest.revision_sha256,
            harness_config_id=harness.id,
            harness_version=harness.version,
            repository_snapshot_id=f"pending:{manifest.repository.base_commit}",
            base_commit=manifest.repository.base_commit,
        )
        with self.sessions.begin() as session:
            session.add(_run_record(run, task.key))
            self._append_event_in_session(
                session,
                run.id,
                RunEventType.STATE,
                {"from": None, "to": RunState.CREATED.value},
            )
        created = self.get_run(run.id)
        assert created is not None
        return created

    def get_run(self, run_id: str) -> Run | None:
        with self.sessions() as session:
            record = session.get(RunRecord, run_id)
            return _domain_run(record) if record is not None else None

    def list_runs(self, limit: int = 100) -> list[Run]:
        with self.sessions() as session:
            records = session.scalars(
                select(RunRecord).order_by(RunRecord.created_at.desc()).limit(limit)
            )
            return [_domain_run(record) for record in records]

    def transition(self, run_id: str, target: RunState, reason: str | None = None) -> Run:
        with self.sessions.begin() as session:
            record = session.get(RunRecord, run_id)
            if record is None:
                raise KeyError(run_id)
            current = _domain_run(record)
            transitioned = transition_run(current, target, reason)
            if transitioned is current:
                return current
            _copy_run(transitioned, record)
            self._append_event_in_session(
                session,
                run_id,
                RunEventType.STATE,
                {"from": current.state.value, "to": target.value, "reason": reason},
            )
        result = self.get_run(run_id)
        assert result is not None
        return result

    def append_event(
        self,
        run_id: str,
        event_type: RunEventType,
        payload: dict[str, Any],
        *,
        redaction_applied: bool = False,
        redaction_rules: tuple[str, ...] = (),
        artifact_ids: tuple[str, ...] = (),
    ) -> RunEvent:
        with self.sessions.begin() as session:
            return self._append_event_in_session(
                session,
                run_id,
                event_type,
                payload,
                redaction_applied=redaction_applied,
                redaction_rules=redaction_rules,
                artifact_ids=artifact_ids,
            )

    def _append_event_in_session(
        self,
        session: Session,
        run_id: str,
        event_type: RunEventType,
        payload: dict[str, Any],
        *,
        redaction_applied: bool = False,
        redaction_rules: tuple[str, ...] = (),
        artifact_ids: tuple[str, ...] = (),
    ) -> RunEvent:
        run = session.get(RunRecord, run_id)
        if run is None:
            raise KeyError(run_id)
        run.last_event_sequence += 1
        event = RunEvent(
            id=new_id(),
            run_id=run_id,
            sequence=run.last_event_sequence,
            timestamp=utc_now(),
            type=event_type,
            payload=payload,
            redaction_applied=redaction_applied,
            redaction_rules=redaction_rules,
            artifact_ids=artifact_ids,
        )
        session.add(
            EventRecord(
                id=event.id,
                run_id=run_id,
                sequence=event.sequence,
                timestamp=event.timestamp,
                type=event.type.value,
                payload_json=dict(event.payload),
                redaction_applied=event.redaction_applied,
                redaction_rules_json=list(event.redaction_rules),
                artifact_ids_json=list(event.artifact_ids),
            )
        )
        return event

    def list_events(self, run_id: str, after: int = 0) -> list[RunEvent]:
        with self.sessions() as session:
            records = session.scalars(
                select(EventRecord)
                .where(EventRecord.run_id == run_id, EventRecord.sequence > after)
                .order_by(EventRecord.sequence)
            )
            return [_domain_event(record) for record in records]

    def put_artifact(self, artifact: Artifact) -> Artifact:
        with self.sessions.begin() as session:
            session.add(
                ArtifactRecord(
                    id=artifact.id,
                    sha256=artifact.sha256,
                    media_type=artifact.media_type,
                    size_bytes=artifact.size_bytes,
                    storage_key=artifact.storage_key,
                    run_id=artifact.provenance.run_id,
                    event_sequence=artifact.provenance.event_sequence,
                    source=artifact.provenance.source,
                    retention=artifact.retention.value,
                    created_at=artifact.created_at,
                )
            )
        return artifact

    def get_artifact(self, artifact_id: str) -> Artifact | None:
        from harnessforge_domain.models import ArtifactProvenance, ArtifactRetention

        with self.sessions() as session:
            record = session.get(ArtifactRecord, artifact_id)
            if record is None:
                return None
            return Artifact(
                id=record.id,
                sha256=record.sha256,
                media_type=record.media_type,
                size_bytes=record.size_bytes,
                storage_key=record.storage_key,
                provenance=ArtifactProvenance(record.run_id, record.event_sequence, record.source),
                retention=ArtifactRetention(record.retention),
                created_at=_required_utc(record.created_at),
            )

    def find_run_artifact(self, run_id: str, source: str) -> Artifact | None:
        with self.sessions() as session:
            record = session.scalar(
                select(ArtifactRecord)
                .where(ArtifactRecord.run_id == run_id, ArtifactRecord.source == source)
                .order_by(ArtifactRecord.created_at.desc())
            )
            return self.get_artifact(record.id) if record is not None else None

    def put_github_export(self, export: GitHubExport) -> GitHubExport:
        with self.sessions.begin() as session:
            session.add(
                GitHubExportRecord(
                    id=export.id,
                    run_id=export.run_id,
                    branch_name=export.branch_name,
                    patch_artifact_id=export.patch_artifact_id,
                    commit_message=export.commit_message,
                    pull_request_body=export.pull_request_body,
                    state=export.state.value,
                    authorized_at=export.authorized_at,
                    remote_url=export.remote_url,
                )
            )
        return export

    def get_github_export(self, export_id: str) -> GitHubExport | None:
        with self.sessions() as session:
            record = session.get(GitHubExportRecord, export_id)
            return _domain_github_export(record) if record is not None else None

    def put_evaluation(self, evaluation: Evaluation) -> Evaluation:
        with self.sessions.begin() as session:
            session.add(
                EvaluationRecord(
                    id=evaluation.id,
                    run_id=evaluation.run_id,
                    evaluator_version=evaluation.evaluator_version,
                    raw_outputs_json=dict(evaluation.raw_outputs),
                    metrics_json=dict(evaluation.metrics),
                    gates_json=[asdict(gate) for gate in evaluation.gates],
                    failure_categories_json=[category.value for category in evaluation.failure_categories],
                    infrastructure_failure=(
                        evaluation.infrastructure_failure.value
                        if evaluation.infrastructure_failure is not None
                        else None
                    ),
                    usage_json=asdict(evaluation.usage),
                    passed=evaluation.passed,
                    created_at=evaluation.created_at,
                )
            )
        return evaluation

    def get_evaluation(self, run_id: str) -> Evaluation | None:
        with self.sessions() as session:
            record = session.scalar(select(EvaluationRecord).where(EvaluationRecord.run_id == run_id))
            if record is None:
                return None
            return Evaluation(
                id=record.id,
                run_id=record.run_id,
                evaluator_version=record.evaluator_version,
                raw_outputs=record.raw_outputs_json,
                metrics=record.metrics_json,
                gates=tuple(GateResult(**gate) for gate in record.gates_json),
                failure_categories=tuple(
                    FailureCategory(category) for category in record.failure_categories_json
                ),
                infrastructure_failure=(
                    FailureCategory(record.infrastructure_failure)
                    if record.infrastructure_failure is not None
                    else None
                ),
                usage=Usage(**record.usage_json),
                created_at=_required_utc(record.created_at),
            )

    def put_experiment(self, experiment: Experiment, task_keys: tuple[str, ...]) -> Experiment:
        with self.sessions.begin() as session:
            session.add(
                ExperimentRecord(
                    id=experiment.id,
                    hypothesis=experiment.hypothesis,
                    baseline_harness_id=experiment.baseline_harness_id,
                    variants_json=list(experiment.variant_harness_ids),
                    task_keys_json=list(task_keys),
                    repeat_count=experiment.repeat_count,
                    random_seed=experiment.random_seed,
                    development_set=experiment.development_set,
                    status=experiment.status.value,
                    run_ids_json=list(experiment.run_ids),
                    decision=experiment.decision.value,
                    created_at=experiment.created_at,
                )
            )
        return experiment

    def get_experiment(self, experiment_id: str) -> Experiment | None:
        with self.sessions() as session:
            record = session.get(ExperimentRecord, experiment_id)
            return _domain_experiment(record) if record is not None else None

    def list_experiments(self) -> list[Experiment]:
        with self.sessions() as session:
            records = session.scalars(
                select(ExperimentRecord).order_by(ExperimentRecord.created_at.desc())
            )
            return [_domain_experiment(record) for record in records]

    def experiment_task_keys(self, experiment_id: str) -> tuple[str, ...]:
        with self.sessions() as session:
            record = session.get(ExperimentRecord, experiment_id)
            if record is None:
                raise KeyError(experiment_id)
            return tuple(record.task_keys_json)

    def update_experiment(
        self,
        experiment_id: str,
        *,
        status: ExperimentStatus,
        run_ids: tuple[str, ...] | None = None,
        decision: ExperimentDecision | None = None,
    ) -> Experiment:
        with self.sessions.begin() as session:
            record = session.get(ExperimentRecord, experiment_id)
            if record is None:
                raise KeyError(experiment_id)
            record.status = status.value
            if run_ids is not None:
                record.run_ids_json = list(run_ids)
            if decision is not None:
                record.decision = decision.value
        updated = self.get_experiment(experiment_id)
        assert updated is not None
        return updated

    def recover_orphans(self) -> list[str]:
        recovered: list[str] = []
        for run in self.list_runs(limit=10_000):
            if run.state.is_terminal or run.state == RunState.CREATED:
                continue
            self.append_event(
                run.id,
                RunEventType.RECOVERY,
                {
                    "last_known_sequence": run.last_event_sequence,
                    "policy": "fail_nonterminal_run_after_service_restart",
                },
            )
            self.transition(run.id, RunState.FAILED, "service restarted without an owned worker")
            recovered.append(run.id)
        return recovered


def task_key(manifest_id: str, revision: str) -> str:
    return f"{manifest_id}:{revision}"


def _parse_stored_manifest(record: TaskRecord) -> TaskManifest:
    from harnessforge_domain import parse_task_manifest

    return parse_task_manifest(record.manifest_json)


def _run_record(run: Run, task_key_value: str) -> RunRecord:
    return RunRecord(
        id=run.id,
        task_key=task_key_value,
        task_manifest_id=run.task_manifest_id,
        task_revision=run.task_revision,
        harness_config_id=run.harness_config_id,
        harness_version=run.harness_version,
        repository_snapshot_id=run.repository_snapshot_id,
        base_commit=run.base_commit,
        state=run.state.value,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
        termination_reason=run.termination_reason,
        last_event_sequence=run.last_event_sequence,
    )


def _copy_run(run: Run, record: RunRecord) -> None:
    record.state = run.state.value
    record.started_at = run.started_at
    record.finished_at = run.finished_at
    record.termination_reason = run.termination_reason


def _domain_run(record: RunRecord) -> Run:
    return Run(
        id=record.id,
        task_manifest_id=record.task_manifest_id,
        task_revision=record.task_revision,
        harness_config_id=record.harness_config_id,
        harness_version=record.harness_version,
        repository_snapshot_id=record.repository_snapshot_id,
        base_commit=record.base_commit,
        state=RunState(record.state),
        created_at=_required_utc(record.created_at),
        started_at=_utc(record.started_at),
        finished_at=_utc(record.finished_at),
        termination_reason=record.termination_reason,
        last_event_sequence=record.last_event_sequence,
    )


def _domain_event(record: EventRecord) -> RunEvent:
    return RunEvent(
        id=record.id,
        run_id=record.run_id,
        sequence=record.sequence,
        timestamp=_utc(record.timestamp) or utc_now(),
        type=RunEventType(record.type),
        payload=record.payload_json,
        redaction_applied=record.redaction_applied,
        redaction_rules=tuple(record.redaction_rules_json),
        artifact_ids=tuple(record.artifact_ids_json),
    )


def _domain_snapshot(record: RepositorySnapshotRecord) -> RepositorySnapshot:
    return RepositorySnapshot(
        id=record.id,
        owner=record.owner,
        name=record.name,
        canonical_url=record.canonical_url,
        base_commit=record.base_commit,
        default_branch=record.default_branch,
        retrieved_at=_required_utc(record.retrieved_at),
        local_snapshot_sha256=record.local_snapshot_sha256,
        source_provenance=record.source_provenance_json,
    )


def _domain_github_export(record: GitHubExportRecord) -> GitHubExport:
    return GitHubExport(
        id=record.id,
        run_id=record.run_id,
        branch_name=record.branch_name,
        patch_artifact_id=record.patch_artifact_id,
        commit_message=record.commit_message,
        pull_request_body=record.pull_request_body,
        state=GitHubExportState(record.state),
        authorized_at=_utc(record.authorized_at),
        remote_url=record.remote_url,
    )


def _domain_experiment(record: ExperimentRecord) -> Experiment:
    return Experiment(
        id=record.id,
        hypothesis=record.hypothesis,
        baseline_harness_id=record.baseline_harness_id,
        variant_harness_ids=tuple(record.variants_json),
        task_manifest_ids=tuple(record.task_keys_json),
        repeat_count=record.repeat_count,
        random_seed=record.random_seed,
        development_set=record.development_set,
        status=ExperimentStatus(record.status),
        run_ids=tuple(record.run_ids_json),
        decision=ExperimentDecision(record.decision),
        created_at=_required_utc(record.created_at),
    )


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _required_utc(value: datetime) -> datetime:
    normalized = _utc(value)
    assert normalized is not None
    return normalized


def redact_payload(payload: Mapping[str, Any], redacted_json: str) -> dict[str, Any]:
    del payload
    parsed = json.loads(redacted_json)
    if not isinstance(parsed, dict):
        raise ValueError("redacted event payload must remain an object")
    return parsed
