from __future__ import annotations

import re
import shutil
import stat
import tempfile
from collections.abc import Callable
from pathlib import Path

_RUN_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$")


class WorkspacePolicyError(ValueError):
    pass


class WorkspaceManager:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def create(self, run_id: str) -> Path:
        if not _RUN_ID_RE.fullmatch(run_id):
            raise WorkspacePolicyError("run id contains unsafe characters")
        return Path(tempfile.mkdtemp(prefix=f"run-{run_id}-", dir=self.root)).resolve()

    def resolve_relative(self, workspace: Path, relative_path: str) -> Path:
        if not relative_path or "\x00" in relative_path:
            raise WorkspacePolicyError("relative path is invalid")
        candidate = (workspace / relative_path).resolve()
        workspace_path = workspace.resolve(strict=True)
        if not workspace_path.is_relative_to(self.root):
            raise WorkspacePolicyError("workspace escapes configured root")
        if not candidate.is_relative_to(workspace_path):
            raise WorkspacePolicyError("path escapes disposable workspace")
        return candidate

    def cleanup(self, workspace: Path) -> None:
        workspace_path = workspace.resolve()
        if workspace_path == self.root or not workspace_path.is_relative_to(self.root):
            raise WorkspacePolicyError("refusing to clean outside a disposable workspace")
        if workspace_path.exists():
            shutil.rmtree(workspace_path, onexc=_remove_readonly)


def _remove_readonly(
    function: Callable[[str], object],
    path: str,
    error: BaseException,
) -> None:
    if not isinstance(error, PermissionError):
        raise error
    Path(path).chmod(stat.S_IWRITE | stat.S_IREAD)
    function(path)
