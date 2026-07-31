# Contributing to HarnessForge

HarnessForge accepts focused changes that improve reproducibility, correctness, security, evidence quality, or usability. Discuss large architecture or benchmark changes in an issue before implementation.

## Development

1. Install Python 3.12, Node 22+, Git, and optionally Docker Desktop.
2. Create a virtual environment and run `python -m pip install -e ".[dev]"`.
3. In `apps/web`, run `npm install`.
4. Run `python scripts/hf.py demo` and `python scripts/hf.py check`.

Do not commit credentials, private repository material, provider transcripts containing secrets, or benchmark reference patches. CI must remain independent of paid APIs.

## Pull requests

- Keep domain logic independent of adapters.
- Add tests proportional to behavioral and security risk.
- Pin benchmark repositories, task revisions, image references, and evaluator versions.
- State a falsifiable hypothesis before harness behavior experiments.
- Report raw outcomes and failures; do not weaken tests to improve results.
- Update threat-model or integration documentation when boundaries change.

By participating, you agree to follow the code of conduct and license your contribution under Apache-2.0.
