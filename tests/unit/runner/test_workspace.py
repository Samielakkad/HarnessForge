import stat
from pathlib import Path

import pytest
from harnessforge_runner import WorkspaceManager, WorkspacePolicyError


def test_resolve_relative_stays_below_workspace(tmp_path: Path) -> None:
    manager = WorkspaceManager(tmp_path / "workspaces")
    workspace = manager.create("run-1")

    assert manager.resolve_relative(workspace, "src/parser.py") == workspace / "src/parser.py"

    with pytest.raises(WorkspacePolicyError, match="escapes"):
        manager.resolve_relative(workspace, "../another-run/secret")


def test_cleanup_is_idempotent_but_refuses_root(tmp_path: Path) -> None:
    manager = WorkspaceManager(tmp_path / "workspaces")
    workspace = manager.create("run-1")
    manager.cleanup(workspace)
    manager.cleanup(workspace)

    with pytest.raises(WorkspacePolicyError, match="refusing"):
        manager.cleanup(manager.root)


def test_cleanup_removes_readonly_git_objects(tmp_path: Path) -> None:
    manager = WorkspaceManager(tmp_path / "workspaces")
    workspace = manager.create("run-readonly")
    git_object = workspace / ".git" / "objects" / "aa" / "object"
    git_object.parent.mkdir(parents=True)
    git_object.write_text("immutable")
    git_object.chmod(stat.S_IREAD)

    manager.cleanup(workspace)

    assert not workspace.exists()
