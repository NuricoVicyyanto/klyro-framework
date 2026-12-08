# Publishing to PyPI

This repository publishes nine coordinated distributions:

- `klyro-core`
- `klyro-cli`
- `klyro-database`
- `klyro-infrastructure`
- `klyro-security`
- `klyro-view`
- `klyro-api`
- `klyro-vite`
- `klyro-testing`

They are versioned together. Do not publish only one package unless the others
are already available at the same version.

## General update flow

Use this flow for every release after the first upload.

### 1. Bump every coordinated version

Update all of these to the same version:

- root `pyproject.toml`
- every `packages/*/pyproject.toml`
- every `packages/*/src/*/_version.py`
- `packages/klyro-cli/src/klyro_cli/templates/project/pyproject.toml`
- generated-project dependency bounds
- `CHANGELOG.md`
- version references in `README.md`, architecture, and release docs

Never reuse a version that already exists on PyPI. A fix after `1.0.0` becomes
`1.0.1`.

### 2. Run gates

```bash
uv lock
uv sync
uv run pytest --cov=packages --cov-report=term-missing
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run bandit -r packages -x "*/templates/*,*/tests/*"
uv run pip-audit
```

### 3. Build and validate

```bash
rm -rf dist
uv build --all-packages --out-dir dist
uv tool run --from twine twine check dist/*
uv publish --dry-run dist/*
```

### 4. Publish

```bash
read -s -p "PyPI token: " UV_PUBLISH_TOKEN
export UV_PUBLISH_TOKEN
echo

uv publish dist/*
```

Use `uv publish dist/*` only when **all files are absent from PyPI**. For a
partial or retried upload, list only the missing files explicitly.

### 5. Verify

```bash
pip index versions klyro-cli
python -m venv .venv-pypi-test
.venv-pypi-test/Scripts/activate
pip install "klyro-cli==1.0.0"
klyro --version
klyro new demo-app
```

Also check that the generated project has no local `[tool.uv.sources]` entries
when installed from PyPI.

## Prerequisites

- PyPI account with 2FA enabled.
- A PyPI API token. For the first release, use an account-scoped token because
  the projects do not exist yet. After the projects exist, prefer one
  project-scoped token per package.
- `uv` installed.
- Clean git working tree and a release commit/tag.

Never commit an API token or paste it into chat. Store it in a password manager
and load it through an environment variable.

### Git Bash / macOS / Linux

```bash
read -s -p "PyPI token: " UV_PUBLISH_TOKEN
export UV_PUBLISH_TOKEN
echo
```

Verify without printing the token:

```bash
test -n "$UV_PUBLISH_TOKEN" && echo "Token tersedia"
```

### PowerShell

```powershell
$env:UV_PUBLISH_TOKEN="pypi-TOKEN_ANDA"
if ($env:UV_PUBLISH_TOKEN) { "Token tersedia" }
```

### CMD

```cmd
set UV_PUBLISH_TOKEN=pypi-TOKEN_ANDA
```

## Pre-release checks

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run bandit -r packages -x "*/templates/*,*/tests/*"
uv run pip-audit
```

Expected current baseline: all tests pass, optional PostgreSQL/MySQL/Redis/S3
tests skip when services are not configured. The v1.0.0 verification baseline is
**448 passed, 9 skipped** with **84.38%** source coverage.

## Build artifacts

```bash
rm -rf dist
uv build --all-packages --out-dir dist
```

This creates a wheel and sdist for every package:

```text
dist/
├── klyro_cli-1.0.0-py3-none-any.whl
├── klyro_cli-1.0.0.tar.gz
├── klyro_core-1.0.0-py3-none-any.whl
├── klyro_core-1.0.0.tar.gz
├── klyro_database-1.0.0-py3-none-any.whl
├── klyro_database-1.0.0.tar.gz
├── klyro_infrastructure-1.0.0-py3-none-any.whl
├── klyro_infrastructure-1.0.0.tar.gz
├── klyro_security-1.0.0-py3-none-any.whl
├── klyro_security-1.0.0.tar.gz
├── klyro_view-1.0.0-py3-none-any.whl
├── klyro_view-1.0.0.tar.gz
├── klyro_api-1.0.0-py3-none-any.whl
├── klyro_api-1.0.0.tar.gz
├── klyro_vite-1.0.0-py3-none-any.whl
├── klyro_vite-1.0.0.tar.gz
├── klyro_testing-1.0.0-py3-none-any.whl
└── klyro_testing-1.0.0.tar.gz
```

Optional metadata validation:

```bash
uv tool run --from twine twine check dist/*
```

Expected result: every wheel and sdist reports `PASSED`.

## Dry run

```bash
uv publish --dry-run dist/*
```

This validates the upload endpoint and file set without publishing.

## Publish to TestPyPI

TestPyPI uses a separate account and token.

```bash
uv publish \
  --publish-url https://test.pypi.org/legacy/ \
  --token "pypi-TOKEN_TESTPYPI" \
  dist/*
```

Test installation:

```bash
python -m venv .venv-test
.venv-test/Scripts/activate
python -m pip install \
  --index-url https://test.pypi.org/simple/ \
  --extra-index-url https://pypi.org/simple/ \
  klyro-cli==1.0.0
klyro --version
```

## Trusted publishing

PyPI supports Trusted Publishing through GitHub Actions OIDC, avoiding long-lived
API tokens.

1. Create a pending publisher (or configure an existing project) on PyPI for the
   repository, workflow filename, and environment name.
2. Repeat for all nine distributions.
3. Use a protected GitHub environment such as `pypi` with required reviewers.
4. Grant only `id-token: write` and `contents: read` to the publishing job.
5. Publish only from a manually approved `workflow_dispatch` release job.

Example job shape:

```yaml
permissions:
  contents: read
  id-token: write

jobs:
  publish:
    runs-on: ubuntu-latest
    environment: pypi
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - run: uv sync
      - run: uv build --all-packages --out-dir dist
      - run: uv tool run --from twine twine check dist/*
      - uses: pypa/gh-action-pypi-publish@release/v1
```

Do not create or enable the workflow until publishing is explicitly authorized.
A token-based `uv publish` remains supported for manual releases.

## Publish to PyPI

```bash
uv publish dist/*
```

The token is read from `UV_PUBLISH_TOKEN`. Explicit form:

```bash
uv publish --token "$UV_PUBLISH_TOKEN" dist/*
```

Upload all packages in one run for a coordinated release.

## Current v1.0.0 release status

Last verified via `pypi.org/pypi/<package>/json`: **2026-12-08 03:02 UTC**.
Re-check immediately before uploading; package indexes and rate limits can change.

Current finding: **no 1.0.0 artifacts are visible on PyPI yet**. Public PyPI still
reports 0.8.0 for core, database, and infrastructure, 0.6.0 for CLI, and 404 for
the five newer distributions. If four uploads were attempted on 2026-12-07, those
uploads did not complete on the public index. Verify the token, target index, and
command output before retrying. Do not assume a command succeeded from its exit
message alone.

| Package | Latest on PyPI | Action for 1.0.0 |
| --- | --- | --- |
| `klyro-core` | 0.8.0 | upload 1.0.0 wheel + sdist |
| `klyro-database` | 0.8.0 | upload 1.0.0 wheel + sdist |
| `klyro-infrastructure` | 0.8.0 | upload 1.0.0 wheel + sdist |
| `klyro-cli` | 0.6.0 | publish last, after new dependencies exist |
| `klyro-security` | not created (404) | create new project |
| `klyro-view` | not created (404) | create new project |
| `klyro-api` | not created (404) | create new project |
| `klyro-vite` | not created (404) | create new project |
| `klyro-testing` | not created (404) | create after another rate window or via Organization |

The current state is still stage 1: `klyro-core`, `klyro-database`, and
`klyro-infrastructure` are at 0.8.0, `klyro-cli` remains at 0.6.0, and the five
newer distributions are still absent.

Do not upload `klyro-cli` 1.0.0 until its new dependencies are available. Do not
run `uv publish dist/*`: it starts alphabetically with `klyro_api` and can hit the
new-project rate limit after some files have already been uploaded.

Prefer one package at a time. After each upload, verify the version on PyPI
before continuing. This avoids a partial upload state that is difficult to
reason about.

### Stage 1 — update existing projects

Upload one package at a time and verify after each command.

```bash
uv publish \
  dist/klyro_core-1.0.0-py3-none-any.whl \
  dist/klyro_core-1.0.0.tar.gz
pip index versions klyro-core

uv publish \
  dist/klyro_database-1.0.0-py3-none-any.whl \
  dist/klyro_database-1.0.0.tar.gz
pip index versions klyro-database

uv publish \
  dist/klyro_infrastructure-1.0.0-py3-none-any.whl \
  dist/klyro_infrastructure-1.0.0.tar.gz
pip index versions klyro-infrastructure
```

Existing projects do not consume the new-project quota.

### Stage 2 — create four new projects after the window

The earliest safe retry after the four 0.6.0 projects were created is approximately:

- **2026-12-08 01:35 UTC**
- **2026-12-08 08:35 WIB**

If PyPI still returns `429 Too many new projects created`, wait longer or use a
PyPI Organization.

```bash
uv publish \
  dist/klyro_security-1.0.0-py3-none-any.whl \
  dist/klyro_security-1.0.0.tar.gz
pip index versions klyro-security

uv publish \
  dist/klyro_view-1.0.0-py3-none-any.whl \
  dist/klyro_view-1.0.0.tar.gz
pip index versions klyro-view

uv publish \
  dist/klyro_api-1.0.0-py3-none-any.whl \
  dist/klyro_api-1.0.0.tar.gz
pip index versions klyro-api

uv publish \
  dist/klyro_vite-1.0.0-py3-none-any.whl \
  dist/klyro_vite-1.0.0.tar.gz
pip index versions klyro-vite
```

This completes the four allowed creations. If any command returns `429`, stop
immediately. Do not continue with the next package. `klyro-view` is uploaded
after `klyro-security` so its dependency order is clear.

### Stage 3 — wait another window, then create `klyro-testing`

```bash
uv publish \
  dist/klyro_testing-1.0.0-py3-none-any.whl \
  dist/klyro_testing-1.0.0.tar.gz
```

### Stage 4 — publish `klyro-cli` last

`klyro-cli 1.0.0` depends on the new packages. Publish it only after they exist:

```bash
uv publish \
  dist/klyro_cli-1.0.0-py3-none-any.whl \
  dist/klyro_cli-1.0.0.tar.gz
```

## Execution plan for 2026-12-08 (today)

Target window: **2026-12-08 01:35 UTC / 08:35 WIB** based on the previous
new-project `429`. The current check is at 03:02 UTC, after that target. Treat the
window as a verification target, not a guarantee. If PyPI still returns
`429 Too many new projects created`, stop immediately, wait longer, or use a PyPI
Organization.

### Phase A — verify and update existing projects

```bash
pip index versions klyro-core
pip index versions klyro-cli
pip index versions klyro-database
pip index versions klyro-infrastructure
```

Then upload only the missing 1.0.0 files for existing projects:

```bash
uv publish \
  dist/klyro_core-1.0.0-py3-none-any.whl \
  dist/klyro_core-1.0.0.tar.gz \
  dist/klyro_database-1.0.0-py3-none-any.whl \
  dist/klyro_database-1.0.0.tar.gz \
  dist/klyro_infrastructure-1.0.0-py3-none-any.whl \
  dist/klyro_infrastructure-1.0.0.tar.gz
```

### Phase B — create four new projects after the window

```bash
uv publish \
  dist/klyro_security-1.0.0-py3-none-any.whl \
  dist/klyro_security-1.0.0.tar.gz \
  dist/klyro_view-1.0.0-py3-none-any.whl \
  dist/klyro_view-1.0.0.tar.gz \
  dist/klyro_api-1.0.0-py3-none-any.whl \
  dist/klyro_api-1.0.0.tar.gz \
  dist/klyro_vite-1.0.0-py3-none-any.whl \
  dist/klyro_vite-1.0.0.tar.gz
```

If the account limit is still four new projects per 24 hours, this completes the
four allowed creations. `klyro-view` is uploaded after `klyro-security` so its
dependency order is clear.

### Phase C — `klyro-testing`

Preferred: use a PyPI Organization so all five new projects can be created in one
window.

Without an Organization, wait for the next 24-hour window, then:

```bash
uv publish \
  dist/klyro_testing-1.0.0-py3-none-any.whl \
  dist/klyro_testing-1.0.0.tar.gz
```

### Phase D — publish `klyro-cli` last

```bash
uv publish \
  dist/klyro_cli-1.0.0-py3-none-any.whl \
  dist/klyro_cli-1.0.0.tar.gz
```

### Phase E — verify the release

```bash
pip index versions klyro-core
pip index versions klyro-cli
pip index versions klyro-database
pip index versions klyro-infrastructure
pip index versions klyro-security
pip index versions klyro-view
pip index versions klyro-api
pip index versions klyro-vite
pip index versions klyro-testing
```

Then install from PyPI in a clean environment and verify the generated project:

```bash
python -m venv .venv-pypi-test
.venv-pypi-test/Scripts/activate
pip install "klyro-cli==1.0.0"
klyro --version
klyro new demo-app
cd demo-app
klyro install
klyro test
```

### Tomorrow checklist

- [ ] Re-check all nine PyPI versions.
- [ ] Confirm the new-project rate-limit window has passed.
- [ ] Upload 1.0.0 for `klyro-core`, `klyro-database`, `klyro-infrastructure`.
- [ ] Create `klyro-security`, `klyro-view`, `klyro-api`, `klyro-vite`.
- [ ] Create `klyro-testing` after another window, or use an Organization.
- [ ] Publish `klyro-cli` last.
- [ ] Run `pip index versions` for all nine packages.
- [ ] Run the clean-install and generated-project checks.
- [ ] Tag and publish only after explicit authorization.

## PyPI new-project rate limit

PyPI limits creation of brand-new projects. Personal accounts have a small
new-project window (currently reported as 4 new projects per 24 hours).
Organizations have a higher limit.

If upload stops with:

```text
429 Too Many Requests
Too many new projects created
```

then:

1. Do not retry repeatedly.
2. Check which projects were created.
3. Wait until the 24-hour window has passed.
4. Upload only the packages that do not exist yet.

Example: during a coordinated first release, four packages may already be live
while `klyro-security` and `klyro-view` are still pending. After the window
passes, upload only those files:

```bash
uv publish \
  dist/klyro_security-1.0.0-py3-none-any.whl \
  dist/klyro_security-1.0.0.tar.gz \
  dist/klyro_view-1.0.0-py3-none-any.whl \
  dist/klyro_view-1.0.0.tar.gz
```

If only wheels were uploaded for the existing projects and their sdists are
missing, upload the sdists separately. Uploading a new file to an existing
project does not count as creating a new project:

```bash
uv publish \
  dist/klyro_core-1.0.0.tar.gz \
  dist/klyro_cli-1.0.0.tar.gz \
  dist/klyro_database-1.0.0.tar.gz \
  dist/klyro_infrastructure-1.0.0.tar.gz
```

Do not run `uv publish dist/*` after a partial upload: PyPI rejects duplicate
filenames. Upload only the missing files.

If the limit persists after 24 hours, use a PyPI Organization or contact PyPI
support. Do not create extra placeholder projects to work around the limit.

## Verify the release

Check the project pages:

```text
https://pypi.org/project/klyro-core/
https://pypi.org/project/klyro-cli/
https://pypi.org/project/klyro-database/
https://pypi.org/project/klyro-infrastructure/
https://pypi.org/project/klyro-security/
https://pypi.org/project/klyro-view/
https://pypi.org/project/klyro-api/
https://pypi.org/project/klyro-vite/
https://pypi.org/project/klyro-testing/
```

Check version availability:

```bash
pip index versions klyro-core
pip index versions klyro-cli
pip index versions klyro-database
pip index versions klyro-infrastructure
pip index versions klyro-security
pip index versions klyro-view
pip index versions klyro-api
pip index versions klyro-vite
pip index versions klyro-testing
```

Clean install test:

```bash
python -m venv .venv-pypi-test
.venv-pypi-test/Scripts/activate
python -m pip install "klyro-cli==1.0.0"
klyro --version
klyro new demo-app
```

Then verify that the generated project does not contain local checkout paths:

```bash
grep -R "tool.uv.sources" demo-app/pyproject.toml
```

When installed from PyPI, generated projects should use published packages, not
local `[tool.uv.sources]` paths.

## Release checklist

- [ ] Version bumped in every `pyproject.toml` and `_version.py`.
- [ ] Generated project dependency bounds updated.
- [ ] Changelog updated.
- [ ] Architecture and user documentation updated.
- [ ] Full tests pass.
- [ ] Ruff and mypy pass.
- [ ] Bandit and pip-audit reviewed.
- [ ] `dist/` rebuilt.
- [ ] `twine check dist/*` passes.
- [ ] `uv publish --dry-run dist/*` passes.
- [ ] All packages published at the same version.
- [ ] Clean install test passes.
- [ ] Git commit and tag created.
- [ ] API token revoked/rotated if it was exposed.

## If a release is wrong

PyPI does not allow replacing an existing version. Do not delete and reuse the
version. Publish a new patch version instead:

1. Fix the package.
2. Bump every package to the next patch version.
3. Rebuild `dist/`.
4. Re-run checks.
5. Publish the new version.

Yanking is only for hiding a broken release; it does not free the version number.

```bash
# Example: yank one broken version from the PyPI web UI.
# Then publish a fixed 0.6.1 release.
```

## CI and Trusted Publishing

For GitHub Actions, prefer PyPI Trusted Publishing instead of a long-lived API
token. Configure the publisher in PyPI, grant `id-token: write` to the workflow,
and publish with `uv publish --trusted-publishing always`.

Never place a token in workflow YAML, repository secrets printed to logs, or
chat messages.
