from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from harnessforge_domain import (
    Evaluation,
    Experiment,
    GitHubExport,
    HarnessConfig,
    RepositorySnapshot,
    Run,
    RunEvent,
    ToolPolicy,
)
from pydantic import BaseModel, ConfigDict, Field


class TaskCreateRequest(BaseModel):
    manifest: dict[str, Any]


class TaskResponse(BaseModel):
    key: str
    id: str
    revision: str
    title: str
    manifest: dict[str, Any]
    created_at: datetime


class GitHubImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1, max_length=2000)
    ref: str | None = Field(default=None, min_length=1, max_length=255)
    task_id: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9._-]{2,127}$")
    image: str = "harnessforge-runner:local"
    setup_command: str | None = None
    test_command: str = "python -m pytest"
    timeout_seconds: int = Field(default=900, ge=1, le=86_400)
    cpu_limit: float = Field(default=2, gt=0, le=64)
    memory_mb: int = Field(default=4096, ge=128, le=262_144)
    pid_limit: int = Field(default=256, ge=16, le=4096)
    disk_mb: int = Field(default=4096, ge=64, le=1_048_576)
    output_limit_bytes: int = Field(default=5_000_000, ge=1024, le=100_000_000)
    writable_paths: list[str] = Field(default_factory=lambda: ["src", "tests"])
    forbidden_paths: list[str] = Field(default_factory=lambda: [".github", ".git"])
    required_tests: list[str] = Field(default_factory=lambda: ["declared-tests"])


class RepositorySnapshotResponse(BaseModel):
    id: str
    owner: str
    name: str
    canonical_url: str
    base_commit: str
    default_branch: str
    retrieved_at: datetime
    local_snapshot_sha256: str
    source_provenance: dict[str, str]

    @classmethod
    def from_domain(cls, snapshot: RepositorySnapshot) -> RepositorySnapshotResponse:
        return cls(
            id=snapshot.id,
            owner=snapshot.owner,
            name=snapshot.name,
            canonical_url=snapshot.canonical_url,
            base_commit=snapshot.base_commit,
            default_branch=snapshot.default_branch,
            retrieved_at=snapshot.retrieved_at,
            local_snapshot_sha256=snapshot.local_snapshot_sha256,
            source_provenance=dict(snapshot.source_provenance),
        )


class GitHubImportResponse(BaseModel):
    snapshot: RepositorySnapshotResponse
    resource_type: str
    source_url: str
    issue_number: int | None
    title: str
    body: str
    labels: list[str]
    manifest: dict[str, Any]
    manifest_revision: str
    requires_review: bool = True
    rate_remaining: int | None
    rate_reset_at: datetime | None
    retry_after_seconds: int | None


class ToolPolicyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed_tools: list[str]
    command_allowlist: list[str] = Field(default_factory=list)
    max_read_bytes: int = Field(default=200_000, ge=1024, le=10_000_000)
    max_search_results: int = Field(default=200, ge=1, le=10_000)
    max_directory_depth: int = Field(default=5, ge=0, le=20)


class HarnessCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{2,127}$")
    version: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=200)
    prompt_version: str = Field(min_length=1, max_length=128)
    tool_policy: ToolPolicyInput
    planning_policy: str = Field(min_length=1, max_length=128)
    context_policy: str = Field(min_length=1, max_length=128)
    memory_policy: str = Field(min_length=1, max_length=128)
    verification_policy: Literal["optional", "required"]
    provider_label: str = Field(min_length=1, max_length=200)
    model_label: str = Field(min_length=1, max_length=200)
    max_iterations: int = Field(ge=1, le=10_000)
    max_tool_calls: int = Field(ge=1, le=100_000)
    model_settings: dict[str, Any] = Field(default_factory=dict)

    def to_domain(self) -> HarnessConfig:
        return HarnessConfig(
            id=self.id,
            version=self.version,
            name=self.name,
            prompt_version=self.prompt_version,
            tool_policy=ToolPolicy(
                allowed_tools=tuple(self.tool_policy.allowed_tools),
                command_allowlist=tuple(self.tool_policy.command_allowlist),
                max_read_bytes=self.tool_policy.max_read_bytes,
                max_search_results=self.tool_policy.max_search_results,
                max_directory_depth=self.tool_policy.max_directory_depth,
            ),
            planning_policy=self.planning_policy,
            context_policy=self.context_policy,
            memory_policy=self.memory_policy,
            verification_policy=self.verification_policy,
            provider_label=self.provider_label,
            model_label=self.model_label,
            max_iterations=self.max_iterations,
            max_tool_calls=self.max_tool_calls,
            model_settings=self.model_settings,
        )


class HarnessResponse(BaseModel):
    id: str
    version: str
    name: str
    config: dict[str, Any]
    created_at: datetime


class RunCreateRequest(BaseModel):
    task_key: str
    harness_config_id: str


class RunResponse(BaseModel):
    id: str
    task_manifest_id: str
    task_revision: str
    harness_config_id: str
    harness_version: str
    repository_snapshot_id: str
    base_commit: str
    state: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    termination_reason: str | None
    last_event_sequence: int

    @classmethod
    def from_domain(cls, run: Run) -> RunResponse:
        return cls(
            id=run.id,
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


class EventResponse(BaseModel):
    id: str
    run_id: str
    sequence: int
    timestamp: datetime
    type: str
    payload: dict[str, Any]
    redaction_applied: bool
    redaction_rules: list[str]
    artifact_ids: list[str]

    @classmethod
    def from_domain(cls, event: RunEvent) -> EventResponse:
        return cls(
            id=event.id,
            run_id=event.run_id,
            sequence=event.sequence,
            timestamp=event.timestamp,
            type=event.type.value,
            payload=dict(event.payload),
            redaction_applied=event.redaction_applied,
            redaction_rules=list(event.redaction_rules),
            artifact_ids=list(event.artifact_ids),
        )


class EvaluationResponse(BaseModel):
    id: str
    run_id: str
    evaluator_version: str
    raw_outputs: dict[str, Any]
    metrics: dict[str, int | float | bool | str | None]
    gates: list[dict[str, Any]]
    failure_categories: list[str]
    infrastructure_failure: str | None
    usage: dict[str, int | None]
    passed: bool
    created_at: datetime

    @classmethod
    def from_domain(cls, evaluation: Evaluation) -> EvaluationResponse:
        return cls(
            id=evaluation.id,
            run_id=evaluation.run_id,
            evaluator_version=evaluation.evaluator_version,
            raw_outputs=dict(evaluation.raw_outputs),
            metrics=dict(evaluation.metrics),
            gates=[
                {
                    "name": gate.name,
                    "passed": gate.passed,
                    "required": gate.required,
                    "detail": gate.detail,
                }
                for gate in evaluation.gates
            ],
            failure_categories=[category.value for category in evaluation.failure_categories],
            infrastructure_failure=(
                evaluation.infrastructure_failure.value
                if evaluation.infrastructure_failure is not None
                else None
            ),
            usage={
                "input_tokens": evaluation.usage.input_tokens,
                "output_tokens": evaluation.usage.output_tokens,
                "reasoning_tokens": evaluation.usage.reasoning_tokens,
                "cached_tokens": evaluation.usage.cached_tokens,
            },
            passed=evaluation.passed,
            created_at=evaluation.created_at,
        )


class HealthComponent(BaseModel):
    status: Literal["ok", "unavailable", "degraded"]
    detail: str


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    database: HealthComponent
    artifact_store: HealthComponent
    docker: HealthComponent
    github: HealthComponent
    provider: HealthComponent


class DemoResponse(BaseModel):
    task: TaskResponse
    harness: HarnessResponse
    run: RunResponse | None = None


class GitHubExportResponse(BaseModel):
    id: str
    run_id: str
    branch_name: str
    patch_artifact_id: str
    commit_message: str
    pull_request_body: str
    state: str
    authorized_at: datetime | None
    remote_url: str | None

    @classmethod
    def from_domain(cls, export: GitHubExport) -> GitHubExportResponse:
        return cls(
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


class ExperimentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hypothesis: str = Field(min_length=10, max_length=5000)
    baseline_harness_id: str = Field(min_length=3, max_length=128)
    variant_harness_ids: list[str] = Field(min_length=1, max_length=20)
    task_keys: list[str] = Field(min_length=1, max_length=100)
    repeat_count: int = Field(default=1, ge=1, le=20)
    random_seed: int = Field(default=1, ge=0, le=2_147_483_647)
    development_set: bool = True


class ExperimentResponse(BaseModel):
    id: str
    hypothesis: str
    baseline_harness_id: str
    variant_harness_ids: list[str]
    task_keys: list[str]
    repeat_count: int
    random_seed: int
    development_set: bool
    status: str
    run_ids: list[str]
    decision: str
    created_at: datetime

    @classmethod
    def from_domain(cls, experiment: Experiment) -> ExperimentResponse:
        return cls(
            id=experiment.id,
            hypothesis=experiment.hypothesis,
            baseline_harness_id=experiment.baseline_harness_id,
            variant_harness_ids=list(experiment.variant_harness_ids),
            task_keys=list(experiment.task_manifest_ids),
            repeat_count=experiment.repeat_count,
            random_seed=experiment.random_seed,
            development_set=experiment.development_set,
            status=experiment.status.value,
            run_ids=list(experiment.run_ids),
            decision=experiment.decision.value,
            created_at=experiment.created_at,
        )


class ExperimentDecisionRequest(BaseModel):
    decision: Literal["keep", "revert", "refine", "inconclusive"]
