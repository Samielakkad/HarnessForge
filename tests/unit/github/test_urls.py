import pytest
from harnessforge_github import GitHubResourceType, GitHubUrlError, parse_github_url


@pytest.mark.parametrize(
    ("value", "resource_type", "number", "canonical"),
    [
        (
            "https://github.com/openai/openai-python.git",
            GitHubResourceType.REPOSITORY,
            None,
            "https://github.com/openai/openai-python",
        ),
        (
            "https://github.com/openai/openai-python/issues/123",
            GitHubResourceType.ISSUE,
            123,
            "https://github.com/openai/openai-python/issues/123",
        ),
        (
            "https://www.github.com/openai/openai-python/pull/456",
            GitHubResourceType.PULL_REQUEST,
            456,
            "https://github.com/openai/openai-python/pull/456",
        ),
    ],
)
def test_parses_supported_github_urls(
    value: str,
    resource_type: GitHubResourceType,
    number: int | None,
    canonical: str,
) -> None:
    resource = parse_github_url(value)

    assert resource.type == resource_type
    assert resource.number == number
    assert resource.canonical_resource_url == canonical


@pytest.mark.parametrize(
    "value",
    [
        "http://github.com/openai/openai-python",
        "https://example.com/openai/openai-python",
        "https://github.com/openai/openai-python/tree/main",
        "https://github.com/openai/openai-python/issues/nope",
        "https://github.com/openai/openai-python?token=secret",
    ],
)
def test_rejects_ambiguous_or_unsupported_urls(value: str) -> None:
    with pytest.raises(GitHubUrlError):
        parse_github_url(value)
