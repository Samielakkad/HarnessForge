from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlparse


class GitHubResourceType(StrEnum):
    REPOSITORY = "repository"
    ISSUE = "issue"
    PULL_REQUEST = "pull_request"


class GitHubUrlError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class GitHubResource:
    owner: str
    repository: str
    type: GitHubResourceType
    number: int | None
    canonical_repository_url: str
    canonical_resource_url: str


def parse_github_url(value: str) -> GitHubResource:
    parsed = urlparse(value.strip())
    if parsed.scheme != "https" or parsed.hostname not in {"github.com", "www.github.com"}:
        raise GitHubUrlError("URL must use HTTPS on github.com")
    if parsed.query or parsed.fragment or parsed.params:
        raise GitHubUrlError("URL must not contain query parameters or fragments")
    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(parts) < 2:
        raise GitHubUrlError("URL must identify a repository")
    owner = parts[0]
    repository = parts[1].removesuffix(".git")
    if not owner or not repository:
        raise GitHubUrlError("repository owner and name are required")
    repository_url = f"https://github.com/{owner}/{repository}"

    if len(parts) == 2:
        return GitHubResource(
            owner=owner,
            repository=repository,
            type=GitHubResourceType.REPOSITORY,
            number=None,
            canonical_repository_url=repository_url,
            canonical_resource_url=repository_url,
        )
    if len(parts) != 4 or parts[2] not in {"issues", "pull"}:
        raise GitHubUrlError("URL must identify a repository, issue, or pull request")
    try:
        number = int(parts[3])
    except ValueError as exc:
        raise GitHubUrlError("issue or pull-request number must be an integer") from exc
    if number < 1:
        raise GitHubUrlError("issue or pull-request number must be positive")
    resource_type = (
        GitHubResourceType.ISSUE if parts[2] == "issues" else GitHubResourceType.PULL_REQUEST
    )
    noun = "issues" if resource_type == GitHubResourceType.ISSUE else "pull"
    return GitHubResource(
        owner=owner,
        repository=repository,
        type=resource_type,
        number=number,
        canonical_repository_url=repository_url,
        canonical_resource_url=f"{repository_url}/{noun}/{number}",
    )

