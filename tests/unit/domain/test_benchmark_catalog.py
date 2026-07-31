from __future__ import annotations

import json
import re
from pathlib import Path


def test_public_benchmark_catalog_is_pinned_disjoint_and_sized() -> None:
    root = Path(__file__).parents[3]
    development = json.loads(
        (root / "benchmarks/development/swe-bench-lite-v1.json").read_text(encoding="utf-8")
    )
    holdout = json.loads(
        (root / "benchmarks/holdout/swe-bench-lite-v1.json").read_text(encoding="utf-8")
    )
    harnesses = json.loads(
        (root / "benchmarks/harnesses/public-benchmark-v1.json").read_text(encoding="utf-8")
    )

    assert len(development["tasks"]) == 10
    assert len(holdout["tasks"]) == 3
    assert len(harnesses["configs"]) == 3
    assert holdout["sealed"] is True
    development_ids = {task["id"] for task in development["tasks"]}
    holdout_ids = {task["id"] for task in holdout["tasks"]}
    assert development_ids.isdisjoint(holdout_ids)
    for suite in (development, holdout):
        assert re.fullmatch(r"[0-9a-f]{40}", suite["source"]["revision"])
        for task in suite["tasks"]:
            assert re.fullmatch(r"[0-9a-f]{40}", task["base_commit"])
            assert task["repository_url"].startswith("https://github.com/")
            assert task["statement"]
            assert task["required_tests"]
