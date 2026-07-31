from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    database_url: str = Field(
        default="sqlite:///./.harnessforge/harnessforge.db",
        validation_alias="HARNESSFORGE_DATABASE_URL",
    )
    artifact_root: Path = Field(
        default=Path(".harnessforge/artifacts"),
        validation_alias="HARNESSFORGE_ARTIFACT_ROOT",
    )
    workspace_root: Path = Field(
        default=Path(".harnessforge/workspaces"),
        validation_alias="HARNESSFORGE_WORKSPACE_ROOT",
    )
    project_root: Path = Field(default=Path.cwd(), validation_alias="HARNESSFORGE_PROJECT_ROOT")
    github_token: str | None = Field(default=None, validation_alias="GITHUB_TOKEN")
    redact_literals: str = Field(default="", validation_alias="HARNESSFORGE_REDACT_LITERALS")

    @property
    def literal_secrets(self) -> tuple[str, ...]:
        values = [value.strip() for value in self.redact_literals.split(",")]
        if self.github_token:
            values.append(self.github_token)
        return tuple(value for value in values if value)
