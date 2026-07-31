from harnessforge_domain import Redactor


def test_redacts_literals_and_marks_rules() -> None:
    redactor = Redactor(literals=("very-secret",))

    result = redactor.redact("header very-secret footer very-secret")

    assert "very-secret" not in result.text
    assert result.text.count("[REDACTED:literal_1]") == 2
    assert result.applied is True
    assert result.rules == ("literal_1",)


def test_redacts_common_token_formats() -> None:
    token = "github_pat_" + "A" * 40

    result = Redactor().redact(f"Authorization: {token}")

    assert token not in result.text
    assert result.rules == ("github_token",)


def test_unmatched_text_is_unchanged() -> None:
    result = Redactor().redact("ordinary test output")

    assert result.text == "ordinary test output"
    assert result.applied is False
    assert result.rules == ()

