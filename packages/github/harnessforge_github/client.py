from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from .urls import GitHubResource, GitHubResourceType, parse_github_url

GITHUB_API_VERSION = "2026-03-10"


class GitHubApiError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        rate_remaining: int | None = None,
        rate_reset_at: datetime | None = None,
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.rate_remaining = rate_remaining
        self.rate_reset_at = rate_reset_at
        self.retry_after_seconds = retry_after_seconds


@dataclass(frozen=True, slots=True)
class RateLimit:
    remaining: int | None
    reset_at: datetime | None
    retry_after_seconds: int | None


@dataclass(frozen=True, slots=True)
class ImportedGitHubTask:
    owner: str
    repository: str
    canonical_repository_url: str
    default_branch: str
    base_commit: str
    title: str
    body: str
    labels: tuple[str, ...]
    number: int | None
    resource_type: GitHubResourceType
    canonical_resource_url: str
    retrieved_at: datetime
    metadata_sha256: str
    rate_limit: RateLimit
    provenance: dict[str, str]


class GitHubClient:
    def __init__(
        self,
        *,
        token: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        base_url: str = "https://api.github.com",
        timeout_seconds: float = 20.0,
    ) -> None:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": GITHUB_API_VERSION,
            "User-Agent": "HarnessForge/0.1",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self._client = httpx.AsyncClient(
            base_url=base_url,
            headers=headers,
            transport=transport,
            timeout=timeout_seconds,
            follow_redirects=True,
        )

    async def __aenter__(self) -> GitHubClient:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def import_task(self, url: str, *, ref: str | None = None) -> ImportedGitHubTask:
        resource = parse_github_url(url)
        repository_response = await self._get(f"/repos/{resource.owner}/{resource.repository}")
        repository_data = _object(repository_response)
        canonical_owner = _nested_string(repository_data, "owner", "login")
        canonical_name = _string(repository_data, "name")
        canonical_repository_url = _string(repository_data, "html_url")
        default_branch = _string(repository_data, "default_branch")

        commit_ref = ref or default_branch
        commit_response = await self._get(
            f"/repos/{canonical_owner}/{canonical_name}/commits/{commit_ref}"
        )
        base_commit = _string(_object(commit_response), "sha")
        if len(base_commit) != 40 or any(character not in "0123456789abcdef" for character in base_commit):
            raise GitHubApiError("GitHub returned an invalid commit SHA")

        title = canonical_name
        body = f"Evaluate changes against {canonical_owner}/{canonical_name} at {base_commit}."
        labels: tuple[str, ...] = ()
        canonical_resource_url = canonical_repository_url
        number: int | None = None
        resource_type = resource.type
        content_response = commit_response
        if resource.number is not None:
            endpoint = "issues" if resource.type == GitHubResourceType.ISSUE else "pulls"
            content_response = await self._get(
                f"/repos/{canonical_owner}/{canonical_name}/{endpoint}/{resource.number}"
            )
            content = _object(content_response)
            title = _string(content, "title")
            body_value = content.get("body")
            body = body_value if isinstance(body_value, str) and body_value.strip() else title
            labels = _labels(content.get("labels"))
            number = _integer(content, "number")
            canonical_resource_url = _string(content, "html_url")

        retrieved_at = datetime.now(UTC)
        rate_limit = _rate_limit(content_response)
        metadata_sha256 = hashlib.sha256(
            f"{canonical_repository_url}@{base_commit}".encode()
        ).hexdigest()
        return ImportedGitHubTask(
            owner=canonical_owner,
            repository=canonical_name,
            canonical_repository_url=canonical_repository_url,
            default_branch=default_branch,
            base_commit=base_commit,
            title=title,
            body=body,
            labels=labels,
            number=number,
            resource_type=resource_type,
            canonical_resource_url=canonical_resource_url,
            retrieved_at=retrieved_at,
            metadata_sha256=metadata_sha256,
            rate_limit=rate_limit,
            provenance={
                "provider": "github_rest_api",
                "api_version": GITHUB_API_VERSION,
                "requested_url": resource.canonical_resource_url,
                "content_url": canonical_resource_url,
                "trust": "untrusted_task_data",
            },
        )

    async def _get(self, path: str) -> httpx.Response:
        try:
            response = await self._client.get(path)
        except httpx.TimeoutException as exc:
            raise GitHubApiError("GitHub API request timed out") from exc
        except httpx.HTTPError as exc:
            raise GitHubApiError("GitHub API request failed") from exc
        if response.is_success:
            return response
        rate = _rate_limit(response)
        message = _public_error_message(response)
        raise GitHubApiError(
            message,
            status_code=response.status_code,
            rate_remaining=rate.remaining,
            rate_reset_at=rate.reset_at,
            retry_after_seconds=rate.retry_after_seconds,
        )


def _object(response: httpx.Response) -> dict[str, Any]:
    try:
        value = response.json()
    except ValueError as exc:
        raise GitHubApiError("GitHub API returned malformed JSON") from exc
    if not isinstance(value, dict):
        raise GitHubApiError("GitHub API returned an unexpected response shape")
    return value


def _string(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value:
        raise GitHubApiError(f"GitHub API response is missing {key}")
    return value


def _integer(data: dict[str, Any], key: str) -> int:
    value = data.get(key)
    if not isinstance(value, int):
        raise GitHubApiError(f"GitHub API response is missing {key}")
    return value


def _nested_string(data: dict[str, Any], parent: str, key: str) -> str:
    nested = data.get(parent)
    if not isinstance(nested, dict):
        raise GitHubApiError(f"GitHub API response is missing {parent}.{key}")
    return _string(nested, key)


def _labels(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    labels = []
    for item in value:
        if isinstance(item, dict) and isinstance(item.get("name"), str):
            labels.append(item["name"])
    return tuple(labels)


def _header_integer(response: httpx.Response, name: str) -> int | None:
    value = response.headers.get(name)
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


def _rate_limit(response: httpx.Response) -> RateLimit:
    reset_epoch = _header_integer(response, "X-RateLimit-Reset")
    return RateLimit(
        remaining=_header_integer(response, "X-RateLimit-Remaining"),
        reset_at=datetime.fromtimestamp(reset_epoch, UTC) if reset_epoch is not None else None,
        retry_after_seconds=_header_integer(response, "Retry-After"),
    )


def _public_error_message(response: httpx.Response) -> str:
    if response.status_code == 404:
        return "GitHub repository or task was not found, or access is not authorized"
    if response.status_code in {401, 403}:
        return "GitHub API access was denied or rate limited"
    if response.status_code == 422:
        return "GitHub rejected the requested repository reference"
    return f"GitHub API returned HTTP {response.status_code}"


def repository_from_url(value: str) -> GitHubResource:
    return parse_github_url(value)
