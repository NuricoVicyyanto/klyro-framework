# PyPI Completion Note: 2026-12-09

**Purpose:** Finish the Klyro 1.0.0 PyPI publication after the new-project rate
limit blocked `klyro-testing` on 2026-12-08.

**Status at the time of writing, 2026-12-08 03:07 UTC:**

| Package | PyPI state | Action |
| --- | --- | --- |
| `klyro-core` | 0.8.0 | upload 1.0.0 |
| `klyro-database` | 0.8.0 | upload 1.0.0 |
| `klyro-infrastructure` | 0.8.0 | upload 1.0.0 |
| `klyro-security` | 1.0.0 | complete |
| `klyro-view` | 1.0.0 | complete |
| `klyro-api` | 1.0.0 | complete |
| `klyro-vite` | 1.0.0 | complete |
| `klyro-testing` | 429 on creation | retry after the window |
| `klyro-cli` | 0.6.0 | publish last |

The four new projects were created at approximately 03:06 UTC on 2026-12-08.
The earliest safe retry for `klyro-testing` is:

- **2026-12-09 03:07 UTC**
- **2026-12-09 10:07 WIB**

If PyPI still returns `429 Too many new projects created`, stop and wait another
window or use a PyPI Organization. Do not retry repeatedly.

## 1. Preconditions

- [ ] `UV_PUBLISH_TOKEN` is set in the current shell.
- [ ] Token has permission for existing and new projects.
- [ ] Local `dist/` contains all 18 Klyro 1.0.0 artifacts.
- [ ] `uv publish --dry-run dist/*` passes.
- [ ] The current time is at or after 2026-12-09 03:07 UTC / 10:07 WIB.
- [ ] PyPI status has been checked immediately before uploading.

Set the token without echoing it:

```bash
read -s -p "PyPI token: " UV_PUBLISH_TOKEN
export UV_PUBLISH_TOKEN
echo
```

Verify artifact count:

```bash
ls -1 dist | wc -l
```

Expected: `18`.

Verify dry run:

```bash
uv publish --dry-run dist/*
```

## 2. Upload existing projects first

These are updates to existing projects. They do not consume the new-project
quota. Upload one package at a time and verify after each command.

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

Stop immediately if any command fails.

## 3. Verify the four new projects

```bash
pip index versions klyro-security
pip index versions klyro-view
pip index versions klyro-api
pip index versions klyro-vite
```

All four should report `1.0.0`. If any version is missing, investigate before
continuing.

## 4. Create `klyro-testing`

Run this only after the retry window opens.

```bash
uv publish \
  dist/klyro_testing-1.0.0-py3-none-any.whl \
  dist/klyro_testing-1.0.0.tar.gz
pip index versions klyro-testing
```

Expected result: `klyro-testing` reports `1.0.0`.

If the command returns `429`:

1. Stop.
2. Do not retry immediately.
3. Do not upload `klyro-cli`.
4. Wait for another window or use a PyPI Organization.
5. Record the timestamp and error in the execution log below.

## 5. Publish `klyro-cli` last

Run this only after `klyro-testing` exists at 1.0.0.

```bash
uv publish \
  dist/klyro_cli-1.0.0-py3-none-any.whl \
  dist/klyro_cli-1.0.0.tar.gz
pip index versions klyro-cli
```

Expected result: `klyro-cli` reports `1.0.0`.

## 6. Verify all nine packages

```bash
for package in \
  klyro-core \
  klyro-database \
  klyro-infrastructure \
  klyro-security \
  klyro-view \
  klyro-api \
  klyro-vite \
  klyro-testing \
  klyro-cli
do
  echo "=== ${package} ==="
  pip index versions "${package}" || true
done
```

Every package must report `1.0.0`.

## 7. Clean install verification

```bash
python -m venv .venv-pypi-test
. .venv-pypi-test/Scripts/activate
pip install "klyro-cli==1.0.0"
klyro --version
klyro new demo-app
cd demo-app
klyro install
klyro test
```

Expected result:

- `klyro --version` prints `Klyro 1.0.0`.
- `klyro new demo-app` creates a project.
- `klyro install` succeeds.
- Generated-project tests pass.

## 8. Post-publication documentation update

After all nine packages are live:

- [ ] Update `docs/release/publishing.md` current status table.
- [ ] Update `docs/release/readiness.md` publication checklist.
- [ ] Update `CHANGELOG.md` if publication status is recorded there.
- [ ] Update `RELEASE_NOTES.md` if needed.
- [ ] Verify that generated projects no longer require local `[tool.uv.sources]`.
- [ ] Run the clean install check again after documentation updates.

Do not create a git tag until all nine packages are verified and tagging is
explicitly authorized.

## 9. Execution log

Fill this table during the operation.

| Time UTC | Package | Command result | PyPI version | Notes |
| --- | --- | --- | --- | --- |
|  | `klyro-core` |  |  |  |
|  | `klyro-database` |  |  |  |
|  | `klyro-infrastructure` |  |  |  |
|  | `klyro-security` |  |  |  |
|  | `klyro-view` |  |  |  |
|  | `klyro-api` |  |  |  |
|  | `klyro-vite` |  |  |  |
|  | `klyro-testing` |  |  |  |
|  | `klyro-cli` |  |  |  |

## 10. Stop conditions

Stop the operation if any of the following occurs:

- authentication fails;
- a package version is already present and cannot be overwritten;
- a 429 rate limit appears;
- a wheel or source distribution is rejected by PyPI;
- the wrong version is uploaded;
- a package is published under the wrong project name;
- the token does not have permission for a project.

Record the exact error and timestamp. Do not continue with dependent packages
until the failure is understood.
