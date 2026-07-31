from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_CONTAINER_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$")


class DockerPolicyError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class DockerPolicy:
    cpu_limit: float
    memory_mb: int
    pid_limit: int
    timeout_seconds: int
    output_limit_bytes: int
    disk_mb: int
    network_enabled: bool = False
    user: str = "65532:65532"

    def __post_init__(self) -> None:
        if not 0 < self.cpu_limit <= 64:
            raise DockerPolicyError("cpu_limit must be greater than 0 and at most 64")
        if not 128 <= self.memory_mb <= 262_144:
            raise DockerPolicyError("memory_mb must be between 128 and 262144")
        if not 16 <= self.pid_limit <= 4096:
            raise DockerPolicyError("pid_limit must be between 16 and 4096")
        if not 1 <= self.timeout_seconds <= 86_400:
            raise DockerPolicyError("timeout_seconds must be between 1 and 86400")
        if not 1024 <= self.output_limit_bytes <= 100_000_000:
            raise DockerPolicyError("output_limit_bytes must be between 1024 and 100000000")
        if not 64 <= self.disk_mb <= 1_048_576:
            raise DockerPolicyError("disk_mb must be between 64 and 1048576")


class DockerCommandBuilder:
    def __init__(self, workspace_root: Path) -> None:
        self.workspace_root = workspace_root.resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)

    def run_command(
        self,
        *,
        container_name: str,
        image: str,
        workspace: Path,
        command: str,
        policy: DockerPolicy,
        approved_environment: dict[str, str] | None = None,
    ) -> list[str]:
        if not _CONTAINER_NAME_RE.fullmatch(container_name):
            raise DockerPolicyError("container name contains unsafe characters")
        if not image or image.startswith("-") or any(character.isspace() for character in image):
            raise DockerPolicyError("image reference is invalid")
        if not command or "\x00" in command:
            raise DockerPolicyError("container command is invalid")

        workspace_path = workspace.resolve(strict=True)
        if not workspace_path.is_dir() or not workspace_path.is_relative_to(self.workspace_root):
            raise DockerPolicyError("workspace must be a directory below the configured root")
        if "," in str(workspace_path):
            raise DockerPolicyError("workspace path contains a comma unsupported by Docker mount syntax")

        environment = approved_environment or {}
        denied_fragments = ("TOKEN", "SECRET", "PASSWORD", "PRIVATE_KEY", "CREDENTIAL")
        for key, value in environment.items():
            if not re.fullmatch(r"[A-Z_][A-Z0-9_]{0,127}", key):
                raise DockerPolicyError(f"environment key {key!r} is invalid")
            if any(fragment in key for fragment in denied_fragments):
                raise DockerPolicyError(f"secret-like environment key {key!r} is forbidden")
            if "\x00" in value:
                raise DockerPolicyError(f"environment value for {key!r} contains NUL")

        network = "bridge" if policy.network_enabled else "none"
        arguments = [
            "docker",
            "run",
            "--name",
            container_name,
            "--label",
            "dev.harnessforge.managed=true",
            "--rm",
            "--init",
            "--read-only",
            "--network",
            network,
            "--user",
            policy.user,
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges:true",
            "--stop-timeout",
            "5",
            "--ulimit",
            "nofile=1024:1024",
            "--pids-limit",
            str(policy.pid_limit),
            "--cpus",
            str(policy.cpu_limit),
            "--memory",
            f"{policy.memory_mb}m",
            "--memory-swap",
            f"{policy.memory_mb}m",
            "--tmpfs",
            f"/tmp:rw,noexec,nosuid,nodev,size={min(policy.disk_mb, 1024)}m",
            "--mount",
            f"type=bind,source={workspace_path},target=/workspace",
            "--workdir",
            "/workspace",
        ]
        for key in sorted(environment):
            arguments.extend(("--env", f"{key}={environment[key]}"))
        arguments.extend((image, "/bin/sh", "-lc", command))
        return arguments

    @staticmethod
    def kill_command(container_name: str) -> list[str]:
        if not _CONTAINER_NAME_RE.fullmatch(container_name):
            raise DockerPolicyError("container name contains unsafe characters")
        return ["docker", "rm", "--force", container_name]
