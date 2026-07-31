from __future__ import annotations

import argparse

import uvicorn

from .app import create_app

app = create_app()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the HarnessForge API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8000, type=int)
    parser.add_argument("--reload", action="store_true")
    arguments = parser.parse_args()
    uvicorn.run(
        "harnessforge_api.main:app",
        host=arguments.host,
        port=arguments.port,
        reload=arguments.reload,
    )


if __name__ == "__main__":
    main()

