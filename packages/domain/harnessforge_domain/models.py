from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Any
from uuid import uuid4


def utc_now() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return str(uuid4())


class RunState(StrEnum):
    CREATED = "created"
    PREPARING = "preparing"
    READY = "ready"
    RUNNING = "running"
    EVALUATING = "evaluating"
    COMPLETED = "completed"
    CANCELLING = "cancelling"
    CANCELLED = "cancelled"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    POLICY_BLOCKED = "policy_blocked"

    @property
    def is_terminal(self) -> bool:
        return self in {
            RunState.COMPLETED,
            RunState.CANCELLED,
            RunState.FAILED,
            RunState.TIMED_OUT,
            RunState.POLICY_BLOCKED,
        }


class RunEventType(StrEnum):
    STATE = "state"
    REASONING_SUMMARY = "reasoning_summary"
    MODEL_MESSAGE = "model_message"
    TOOL_REQUEST = "tool_request"
    TOOL_RESULT = "tool_result"
    FILE_CHANGE = "file_change"
    COMMAND = "command"
    TEST = "test"
    WARNING = "warning"
    POLICY_DECISION = "policy_decision"
    EVALUATOR_RESULT = "evaluator_result"
    ARTIFACT = "artifact"
    RECOVERY = "recovery"
    CLEANUP = "cleanup"


class FailureCategory(StrEnum):
    ENVIRONMENT_SETUP = "environment_setup_failure"
    REPOSITORY_UNDERSTANDING = "repository_understanding_failure"
    INCORRECT_PLAN = "incorrect_plan"
    WRONG_FILE = "wrong_file_modification"
    INCOMPLETE_IMPLEMENTATION = "incomplete_implementation"
    FUNCTIONAL_TEST = "functional_test_failure"
    REGRESSION = "regression_introduced"
    TOOL_MISUSE = "tool_misuse"
    MALFORMED_TOOL_CALL = "malformed_tool_call"
    REPEATED_LOOP = "repeated_unsuccessful_loop"
    CONTEXT_LOSS = "context_loss_or_contradiction"
    PREMATURE_COMPLETION = "premature_completion"
    TIMEOUT = "timeout_resource_exhaustion"
    SANDBOX_POLICY = "sandbox_policy_violation"
    PROVIDER_NETWORK = "provider_or_network_failure"
    EVALUATOR_INFRASTRUCTURE = "evaluator_infrastructure_failure"


class ArtifactRetention(StrEnum):
    RUN = "run"
    EXPERIMENT = "experiment"
    PINNED = "pinned"


class ExperimentStatus(StrEnum):
    DRAFT = "draft"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


class ExperimentDecision(StrEnum):
    PENDING = "pending"
    KEEP = "keep"
    REVERT = "revert"
    REFINE = "refine"
    INCONCLUSIVE = "inconclusive"


class GitHubExportState(StrEnum):
    PREPARED = "prepared"
    AUTHORIZED = "authorized"
    PUSHED = "pushed"
    DRAFT_PR_CREATED = "draft_pr_created"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class RepositorySnapshot:
    id: str
    owner: str
    name: str
    canonical_url: str
    base_commit: str
    default_branch: str
    retrieved_at: datetime
    local_snapshot_sha256: str
    source_provenance: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class RepositorySpec:
    url: str
    base_commit: str


@dataclass(frozen=True, slots=True)
class TaskSpec:
    statement: str
    source_issue_url: str | None = None


@dataclass(frozen=True, slots=True)
class EnvironmentSpec:
    image: str
    setup_command: str | None
    network_during_setup: bool


@dataclass(frozen=True, slots=True)
class ExecutionSpec:
    test_command: str
    timeout_seconds: int
    cpu_limit: float
    memory_mb: int
    pid_limit: int
    disk_mb: int
    output_limit_bytes: int


@dataclass(frozen=True, slots=True)
class ConstraintSpec:
    writable_paths: tuple[str, ...]
    forbidden_paths: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EvaluationSpec:
    required_tests: tuple[str, ...]
    regression_command: str | None
    policy_gates: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TaskManifest:
    schema_version: int
    id: str
    title: str
    repository: RepositorySpec
    task: TaskSpec
    environment: EnvironmentSpec
    execution: ExecutionSpec
    constraints: ConstraintSpec
    evaluation: EvaluationSpec
    revision_sha256: str


@dataclass(frozen=True, slots=True)
class ToolPolicy:
    allowed_tools: tuple[str, ...]
    command_allowlist: tuple[str, ...] = ()
    max_read_bytes: int = 200_000
    max_search_results: int = 200
    max_directory_depth: int = 5


@dataclass(frozen=True, slots=True)
class HarnessConfig:
    id: str
    version: str
    name: str
    prompt_version: str
    tool_policy: ToolPolicy
    planning_policy: str
    context_policy: str
    memory_policy: str
    verification_policy: str
    provider_label: str
    model_label: str
    max_iterations: int
    max_tool_calls: int
    model_settings: Mapping[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=utc_now)


@dataclass(frozen=True, slots=True)
class Run:
    id: str
    task_manifest_id: str
    task_revision: str
    harness_config_id: str
    harness_version: str
    repository_snapshot_id: str
    base_commit: str
    state: RunState = RunState.CREATED
    created_at: datetime = field(default_factory=utc_now)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    termination_reason: str | None = None
    last_event_sequence: int = 0


@dataclass(frozen=True, slots=True)
class RunEvent:
    id: str
    run_id: str
    sequence: int
    timestamp: datetime
    type: RunEventType
    payload: Mapping[str, Any]
    redaction_applied: bool = False
    redaction_rules: tuple[str, ...] = ()
    artifact_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "payload", MappingProxyType(dict(self.payload)))


@dataclass(frozen=True, slots=True)
class ArtifactProvenance:
    run_id: str | None
    event_sequence: int | None
    source: str


@dataclass(frozen=True, slots=True)
class Artifact:
    id: str
    sha256: str
    media_type: str
    size_bytes: int
    storage_key: str
    provenance: ArtifactProvenance
    retention: ArtifactRetention
    created_at: datetime = field(default_factory=utc_now)


@dataclass(frozen=True, slots=True)
class Usage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    reasoning_tokens: int | None = None
    cached_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class GateResult:
    name: str
    passed: bool
    required: bool
    detail: str


@dataclass(frozen=True, slots=True)
class Evaluation:
    id: str
    run_id: str
    evaluator_version: str
    raw_outputs: Mapping[str, Any]
    metrics: Mapping[str, int | float | bool | str | None]
    gates: tuple[GateResult, ...]
    failure_categories: tuple[FailureCategory, ...] = ()
    infrastructure_failure: FailureCategory | None = None
    usage: Usage = field(default_factory=Usage)
    created_at: datetime = field(default_factory=utc_now)

    @property
    def passed(self) -> bool:
        return self.infrastructure_failure is None and all(
            gate.passed for gate in self.gates if gate.required
        )


@dataclass(frozen=True, slots=True)
class Experiment:
    id: str
    hypothesis: str
    baseline_harness_id: str
    variant_harness_ids: tuple[str, ...]
    task_manifest_ids: tuple[str, ...]
    repeat_count: int
    random_seed: int
    development_set: bool
    status: ExperimentStatus = ExperimentStatus.DRAFT
    run_ids: tuple[str, ...] = ()
    decision: ExperimentDecision = ExperimentDecision.PENDING
    created_at: datetime = field(default_factory=utc_now)


@dataclass(frozen=True, slots=True)
class GitHubExport:
    id: str
    run_id: str
    branch_name: str
    patch_artifact_id: str
    commit_message: str
    pull_request_body: str
    state: GitHubExportState = GitHubExportState.PREPARED
    authorized_at: datetime | None = None
    remote_url: str | None = None
