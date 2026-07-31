def parse_settings(line: str) -> dict[str, str]:
    """Parse comma-separated key/value settings."""

    return dict(part.split("=", 1) for part in line.split(","))

