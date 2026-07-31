from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class TaskRecord(Base):
    __tablename__ = "tasks"

    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    manifest_id: Mapped[str] = mapped_column(String(128), index=True)
    revision: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(200))
    manifest_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RepositorySnapshotRecord(Base):
    __tablename__ = "repository_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner: Mapped[str] = mapped_column(String(255), index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    canonical_url: Mapped[str] = mapped_column(String(2000))
    base_commit: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    default_branch: Mapped[str] = mapped_column(String(255))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    local_snapshot_sha256: Mapped[str] = mapped_column(String(64))
    source_provenance_json: Mapped[dict[str, str]] = mapped_column(JSON)


class HarnessRecord(Base):
    __tablename__ = "harness_configs"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    version: Mapped[str] = mapped_column(String(128))
    name: Mapped[str] = mapped_column(String(200))
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RunRecord(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_key: Mapped[str] = mapped_column(ForeignKey("tasks.key"), index=True)
    task_manifest_id: Mapped[str] = mapped_column(String(128))
    task_revision: Mapped[str] = mapped_column(String(64))
    harness_config_id: Mapped[str] = mapped_column(ForeignKey("harness_configs.id"), index=True)
    harness_version: Mapped[str] = mapped_column(String(128))
    repository_snapshot_id: Mapped[str] = mapped_column(String(128))
    base_commit: Mapped[str] = mapped_column(String(40))
    state: Mapped[str] = mapped_column(String(32), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    termination_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_event_sequence: Mapped[int] = mapped_column(Integer, default=0)


class EventRecord(Base):
    __tablename__ = "run_events"
    __table_args__ = (UniqueConstraint("run_id", "sequence", name="uq_run_event_sequence"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    type: Mapped[str] = mapped_column(String(64), index=True)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    redaction_applied: Mapped[bool] = mapped_column(Boolean, default=False)
    redaction_rules_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    artifact_ids_json: Mapped[list[str]] = mapped_column(JSON, default=list)


class ArtifactRecord(Base):
    __tablename__ = "artifacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    media_type: Mapped[str] = mapped_column(String(200))
    size_bytes: Mapped[int] = mapped_column(Integer)
    storage_key: Mapped[str] = mapped_column(String(200))
    run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"), nullable=True, index=True)
    event_sequence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(200))
    retention: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EvaluationRecord(Base):
    __tablename__ = "evaluations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), unique=True, index=True)
    evaluator_version: Mapped[str] = mapped_column(String(128))
    raw_outputs_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    gates_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    failure_categories_json: Mapped[list[str]] = mapped_column(JSON)
    infrastructure_failure: Mapped[str | None] = mapped_column(String(128), nullable=True)
    usage_json: Mapped[dict[str, int | None]] = mapped_column(JSON)
    passed: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ExperimentRecord(Base):
    __tablename__ = "experiments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    hypothesis: Mapped[str] = mapped_column(Text)
    baseline_harness_id: Mapped[str] = mapped_column(String(128))
    variants_json: Mapped[list[str]] = mapped_column(JSON)
    task_keys_json: Mapped[list[str]] = mapped_column(JSON)
    repeat_count: Mapped[int] = mapped_column(Integer)
    random_seed: Mapped[int] = mapped_column(Integer)
    development_set: Mapped[bool] = mapped_column(Boolean)
    status: Mapped[str] = mapped_column(String(32))
    run_ids_json: Mapped[list[str]] = mapped_column(JSON)
    decision: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class GitHubExportRecord(Base):
    __tablename__ = "github_exports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    branch_name: Mapped[str] = mapped_column(String(255))
    patch_artifact_id: Mapped[str] = mapped_column(ForeignKey("artifacts.id"))
    commit_message: Mapped[str] = mapped_column(String(500))
    pull_request_body: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(32))
    authorized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    remote_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)


def make_engine(database_url: str) -> Engine:
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)


def make_session_factory(database_url: str) -> sessionmaker[Session]:
    return sessionmaker(bind=make_engine(database_url), expire_on_commit=False)
