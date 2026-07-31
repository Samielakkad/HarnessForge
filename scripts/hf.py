from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "apps" / "web"
PYTHON_PATHS = [
    ROOT / "apps" / "api",
    ROOT / "packages" / "domain",
    ROOT / "packages" / "runner",
    ROOT / "packages" / "providers",
    ROOT / "packages" / "evaluators",
    ROOT / "packages" / "github",
]
for source_path in reversed(PYTHON_PATHS):
    sys.path.insert(0, str(source_path))


def environment() -> dict[str, str]:
    values = dict(os.environ)
    existing = values.get("PYTHONPATH")
    paths = [str(path) for path in PYTHON_PATHS]
    if existing:
        paths.append(existing)
    values["PYTHONPATH"] = os.pathsep.join(paths)
    values.setdefault("HARNESSFORGE_PROJECT_ROOT", str(ROOT))
    values.setdefault(
        "RUFF_CACHE_DIR",
        str(Path(tempfile.gettempdir()) / "harnessforge-ruff-cache"),
    )
    return values


def run(command: Sequence[str], *, cwd: Path = ROOT, optional: bool = False) -> bool:
    print(f"+ {' '.join(command)}", flush=True)
    result = subprocess.run(command, cwd=cwd, env=environment(), check=False)
    if result.returncode and not optional:
        raise SystemExit(result.returncode)
    return result.returncode == 0


def executable(name: str) -> str:
    found = shutil.which(name)
    if found is None:
        raise SystemExit(f"required executable {name!r} is not on PATH")
    return found


def package_manager() -> str:
    if (WEB / "pnpm-lock.yaml").is_file() and shutil.which("pnpm"):
        return executable("pnpm")
    return executable("npm")


def check(group: str) -> None:
    python = sys.executable
    if group in {"all", "backend", "backend-unit", "backend-integration"}:
        run([python, "-m", "ruff", "check", "."])
        run([python, "-m", "mypy", "apps", "packages", "tests"])
        test_paths = {
            "backend-unit": ["tests/unit"],
            "backend-integration": ["tests/integration", "-m", "not docker"],
        }.get(group, ["tests", "-m", "not docker"])
        run([python, "-m", "pytest", "-p", "no:cacheprovider", *test_paths])
    if group in {"all", "frontend"}:
        manager = package_manager()
        run([manager, "run", "lint"], cwd=WEB)
        run([manager, "run", "test"], cwd=WEB)
        run([manager, "run", "build"], cwd=WEB)
        run([manager, "run", "test:e2e"], cwd=WEB)
    if group == "e2e":
        run([package_manager(), "run", "test:e2e"], cwd=WEB)
    if group in {"all", "contract"}:
        check_contract()
    if group in {"all", "docker"}:
        docker = shutil.which("docker")
        if docker is None:
            message = "SKIP docker: executable is not on PATH"
            if group == "docker":
                raise SystemExit(message)
            print(message)
        else:
            run([docker, "info"])
            run([python, "-m", "pytest", "-p", "no:cacheprovider", "-m", "docker"])
            run([docker, "build", "-f", "Dockerfile.runner", "-t", "harnessforge-runner:local", "."])


def check_contract() -> None:
    from harnessforge_api import create_app
    from harnessforge_api.config import Settings

    with tempfile.TemporaryDirectory(prefix="harnessforge-contract-") as temporary:
        root = Path(temporary)
        settings = Settings(
            project_root=ROOT,
            database_url=f"sqlite:///{(root / 'contract.db').as_posix()}",
            artifact_root=root / "artifacts",
            workspace_root=root / "workspaces",
        )
        openapi_path = root / "openapi.json"
        generated_path = root / "schema.d.ts"
        openapi_path.write_text(json.dumps(create_app(settings).openapi()), encoding="utf-8")
        run(
            [
                package_manager(),
                "exec",
                "--",
                "openapi-typescript",
                str(openapi_path),
                "--output",
                str(generated_path),
            ],
            cwd=WEB,
        )
        committed = WEB / "src" / "api" / "schema.d.ts"
        if generated_path.read_bytes() != committed.read_bytes():
            raise SystemExit("generated OpenAPI contract is stale; run npm run types:generate")
        print("OpenAPI contract is current")


def demo() -> None:
    from fastapi.testclient import TestClient

    from harnessforge_api import create_app
    from harnessforge_api.config import Settings

    settings = Settings(project_root=ROOT)
    with TestClient(create_app(settings)) as client:
        response = client.post("/api/demo/run", params={"wait": "true"})
        response.raise_for_status()
        payload = response.json()
        run_data = payload["run"]
        evaluation = client.get(f"/api/runs/{run_data['id']}/evaluation").json()
        print(
            json.dumps(
                {
                    "run_id": run_data["id"],
                    "state": run_data["state"],
                    "passed": evaluation["passed"],
                    "base_commit": run_data["base_commit"],
                },
                indent=2,
            )
        )


def github_smoke() -> None:
    from harnessforge_github import GitHubClient

    expected_sha = "d16bfe05a744909de4b27f5875fe0d4ed41ce607"

    async def verify() -> dict[str, object]:
        async with GitHubClient() as client:
            imported = await client.import_task(
                "https://github.com/astropy/astropy/issues/12907",
                ref=expected_sha,
            )
        if imported.base_commit != expected_sha:
            raise RuntimeError("GitHub returned a different commit than the pinned smoke task")
        return {
            "repository": f"{imported.owner}/{imported.repository}",
            "issue_number": imported.number,
            "base_commit": imported.base_commit,
            "trust": imported.provenance["trust"],
            "rate_remaining": imported.rate_limit.remaining,
        }

    print(json.dumps(asyncio.run(verify()), indent=2))


def serve(host: str, api_port: int, web_port: int) -> None:
    manager = package_manager()
    processes = [
        subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "harnessforge_api.main:app", "--host", host, "--port", str(api_port)],
            cwd=ROOT,
            env=environment(),
        ),
        subprocess.Popen(
            [manager, "run", "dev", "--", "--host", host, "--port", str(web_port)],
            cwd=WEB,
            env=environment(),
        ),
    ]
    print(f"HarnessForge: http://{host}:{web_port}")
    try:
        while all(process.poll() is None for process in processes):
            time.sleep(0.25)
    except KeyboardInterrupt:
        pass
    finally:
        for process in processes:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
        for process in processes:
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()


def main() -> None:
    parser = argparse.ArgumentParser(prog="hf", description="HarnessForge cross-platform task runner")
    subparsers = parser.add_subparsers(dest="command", required=True)
    check_parser = subparsers.add_parser("check")
    check_parser.add_argument(
        "--group",
        choices=(
            "all",
            "backend",
            "backend-unit",
            "backend-integration",
            "frontend",
            "docker",
            "contract",
            "e2e",
        ),
        default="all",
    )
    subparsers.add_parser("demo")
    subparsers.add_parser("github-smoke")
    serve_parser = subparsers.add_parser("serve")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--api-port", type=int, default=8000)
    serve_parser.add_argument("--web-port", type=int, default=5173)
    arguments = parser.parse_args()
    if arguments.command == "check":
        check(arguments.group)
    elif arguments.command == "demo":
        demo()
    elif arguments.command == "github-smoke":
        github_smoke()
    else:
        serve(arguments.host, arguments.api_port, arguments.web_port)


if __name__ == "__main__":
    main()
