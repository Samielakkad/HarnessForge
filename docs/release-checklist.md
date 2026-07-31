# Release Checklist

- [ ] `python scripts/hf.py check` passes in a clean checkout.
- [ ] Empty-database upgrade to Alembic head and downgrade test pass.
- [ ] Docker runner success, failure, timeout, cancellation, output, disk, traversal, and cleanup tests pass on Linux and Docker Desktop.
- [ ] Frontend desktop and mobile Playwright flows pass with no console errors or overflow.
- [ ] Deterministic smoke benchmark passes without credentials.
- [ ] Development and isolated holdout reports name sample size, failures, exclusions, and limitations.
- [ ] Base images and benchmark commits are pinned and license suitability is reviewed.
- [ ] Threat model, integration docs, screenshots, changelog, and community files match actual behavior.
- [ ] Dependency and secret scanning are clean.
- [ ] Release workflow artifacts are inspected. Publication remains a separate authorized action.

## Recommended branch protection

Require pull requests, one approving review, dismissal of stale approvals, conversation resolution, linear history, and passing `backend`, `frontend`, `container`, and `smoke-benchmark` checks. Restrict force pushes and deletion. Apply these settings manually in the repository; HarnessForge does not change remote settings.
