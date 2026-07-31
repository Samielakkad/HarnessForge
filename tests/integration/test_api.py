from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from harnessforge_domain import RunState

from harnessforge_api import create_app
from harnessforge_api.config import Settings


def _settings(tmp_path: Path) -> Settings:
    project_root = Path(__file__).parents[2]
    return Settings(
        database_url=f"sqlite:///{(tmp_path / 'harnessforge.db').as_posix()}",
        artifact_root=tmp_path / "artifacts",
        workspace_root=tmp_path / "workspaces",
        project_root=project_root,
    )


def test_demo_run_persists_trace_evaluation_and_patch(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))

    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["database"]["status"] == "ok"

        response = client.post("/api/demo/run", params={"wait": "true"})
        assert response.status_code == 200, response.text
        run = response.json()["run"]
        assert run["state"] == "completed"
        assert run["base_commit"] == "3e60df71fa84835c2d51bf392c227fb9225cc24b"

        events_response = client.get(f"/api/runs/{run['id']}/events")
        assert events_response.status_code == 200
        events = events_response.json()
        assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
        event_types = {event["type"] for event in events}
        assert {"reasoning_summary", "file_change", "test", "artifact", "evaluator_result"} <= event_types

        evaluation_response = client.get(f"/api/runs/{run['id']}/evaluation")
        assert evaluation_response.status_code == 200
        evaluation = evaluation_response.json()
        assert evaluation["passed"] is True
        assert evaluation["metrics"]["required_test_pass_rate"] == 1.0
        assert evaluation["metrics"]["policy_violation_count"] == 0

        artifact_event = next(event for event in events if event["type"] == "artifact")
        artifact_id = artifact_event["payload"]["artifact_id"]
        artifact_response = client.get(f"/api/artifacts/{artifact_id}")
        assert artifact_response.status_code == 200
        assert artifact_response.headers["digest"].startswith("sha-256=")
        assert b"import shlex" in artifact_response.content

        replay = client.get(
            f"/api/runs/{run['id']}/events/stream",
            headers={"Last-Event-ID": "2"},
        )
        assert replay.status_code == 200
        assert "id: 1\n" not in replay.text
        assert "id: 2\n" not in replay.text
        assert "event: evaluator_result" in replay.text


def test_manifest_errors_are_actionable(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))

    with TestClient(app) as client:
        response = client.post("/api/tasks", json={"manifest": {"schema_version": 99}})

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, list)
    assert any("schema_version" in message for message in detail)
    assert any("repository" in message for message in detail)


def test_service_restart_marks_orphaned_run_failed_with_recovery_event(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    first_app = create_app(settings)

    with TestClient(first_app) as client:
        seeded = client.post("/api/demo/seed").json()
        created = client.post(
            "/api/runs",
            json={
                "task_key": seeded["task"]["key"],
                "harness_config_id": seeded["harness"]["id"],
            },
        ).json()
        first_app.state.store.transition(created["id"], RunState.PREPARING)

    second_app = create_app(settings)
    with TestClient(second_app) as client:
        run = client.get(f"/api/runs/{created['id']}").json()
        events = client.get(f"/api/runs/{created['id']}/events").json()

    assert run["state"] == "failed"
    assert run["termination_reason"] == "service restarted without an owned worker"
    assert any(event["type"] == "recovery" for event in events)


def test_create_run_requires_existing_task_and_harness(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))

    with TestClient(app) as client:
        response = client.post(
            "/api/runs",
            json={"task_key": "missing", "harness_config_id": "missing"},
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "task not found"


def test_successful_demo_prepares_local_github_export_without_remote_write(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))

    with TestClient(app) as client:
        run = client.post("/api/demo/run", params={"wait": "true"}).json()["run"]
        prepared = client.post(f"/api/runs/{run['id']}/github-export")
        assert prepared.status_code == 201, prepared.text
        export = prepared.json()
        assert export["state"] == "prepared"
        assert export["remote_url"] is None
        assert export["authorized_at"] is None
        assert export["branch_name"].startswith("harnessforge/parser-regression-")
        assert "manual review" in export["pull_request_body"]

        fetched = client.get(f"/api/github-exports/{export['id']}")
        assert fetched.status_code == 200
        assert fetched.json() == export


def test_failed_or_unexecuted_run_cannot_be_exported(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))

    with TestClient(app) as client:
        seeded = client.post("/api/demo/seed").json()
        run = client.post(
            "/api/runs",
            json={
                "task_key": seeded["task"]["key"],
                "harness_config_id": seeded["harness"]["id"],
            },
        ).json()
        response = client.post(f"/api/runs/{run['id']}/github-export")

    assert response.status_code == 409


def test_paired_experiment_executes_and_exports_raw_reports(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))

    with TestClient(app) as client:
        seeded = client.post("/api/demo/seed").json()
        baseline = dict(seeded["harness"]["config"])
        baseline.update(
            {
                "id": "baseline-optional-v1",
                "name": "Verification optional",
                "verification_policy": "optional",
            }
        )
        created_harness = client.post("/api/harnesses", json=baseline)
        assert created_harness.status_code == 201, created_harness.text

        created = client.post(
            "/api/experiments",
            json={
                "hypothesis": "Required verification preserves fixture correctness without policy regressions.",
                "baseline_harness_id": "baseline-optional-v1",
                "variant_harness_ids": [seeded["harness"]["id"]],
                "task_keys": [seeded["task"]["key"]],
                "repeat_count": 2,
                "random_seed": 17,
                "development_set": True,
            },
        )
        assert created.status_code == 201, created.text
        experiment_id = created.json()["id"]

        executed = client.post(
            f"/api/experiments/{experiment_id}/execute",
            params={"wait": "true"},
        )
        assert executed.status_code == 202, executed.text
        assert executed.json()["status"] == "completed"
        assert len(executed.json()["run_ids"]) == 4

        json_report = client.get(f"/api/experiments/{experiment_id}/report.json")
        markdown_report = client.get(f"/api/experiments/{experiment_id}/report.md")
        assert json_report.status_code == 200
        report = json_report.json()
        assert len(report["raw_runs"]) == 4
        assert report["experiment"]["set_kind"] == "development"
        assert report["aggregates"]["baseline-optional-v1"]["sample_size"] == 2
        assert report["aggregates"][seeded["harness"]["id"]]["success_rate"] == 1.0
        assert markdown_report.status_code == 200
        assert "## Raw Runs" in markdown_report.text
        assert "tiny samples" in markdown_report.text
