# Developer Cheatsheet — juniper-cascor-worker

**Version**: 1.1.6
**Date**: 2026-11-29
**Project**: juniper-cascor-worker

---

## Common Commands

| Command | Description |
|---------|-------------|
| `pip install -e ".[dev]"` | Install in development mode |
| `pip install juniper-cascor-worker` | Install from PyPI |
| `pytest tests/ -v` | Run all tests |
| `python3 util/run_tests.py` | Run CI's test lanes with CI's commands, the coverage gates included ([REFERENCE.md § Running Tests Locally](REFERENCE.md#running-tests-locally)) |
| `pytest tests/ -m unit -v` | Run unit tests only |
| `make coverage` / `bash util/run_coverage.bash` | Reproduce the full CI coverage gates locally |
| `pytest tests/ --cov=juniper_cascor_worker --cov-report=term-missing --cov-fail-under=80` | Quick aggregate coverage check |
| `mypy juniper_cascor_worker --ignore-missing-imports` | Type checking |
| `flake8 juniper_cascor_worker --max-line-length=120` | Linting |
| `black --check juniper_cascor_worker` | Format check |
| `isort --check-only juniper_cascor_worker` | Import order check |

---

## CI and Security Workflows

| Workflow | Trigger | Purpose |
|----------|---------|---------|
| `.github/workflows/ci.yml` | Pushes, PRs, manual dispatch | Main quality gate: pre-commit, docs links, tests, build, dependency docs, and security scans |
| `.github/workflows/codeql.yml` | Pushes to `main`/`develop`, PRs to `main`, weekly schedule | CodeQL semantic SAST for Python with `security-and-quality` queries |
| `.github/workflows/security-scan.yml` | Weekly schedule, manual dispatch | Scheduled Bandit and pip-audit scan with uploaded security reports |

Security scan behavior:

- `ci.yml` runs Gitleaks, Bandit SARIF upload, and pip-audit as the PR-facing `security` job. [Secret scan (Gitleaks)](#secret-scan-gitleaks) below says what Gitleaks scans on each event.
- Bandit writes `reports/security/bandit.sarif`; `github/codeql-action/upload-sarif` publishes it to GitHub code scanning.
- `codeql.yml` uses the CodeQL `init`, `autobuild`, and `analyze` actions for Python.
- GitHub Actions are SHA-pinned with version comments. Dependabot bumps should update both the pinned SHA and the trailing version comment together.
- The pip-audit jobs currently ignore `CVE-2026-3219` for the runner-provided pip version until an upstream fix is available; re-check that exception when changing the audit workflow.
- `@claude` mentions are handled by `.github/workflows/claude.yml`. The mention gate, permissions, and secret input are in [Claude Code workflow](#claude-code-workflow).

### Secret scan (Gitleaks)

Gitleaks runs in one place, the `security` job (`Security Scans`, a required check) of `.github/workflows/ci.yml`. The weekly `security-scan.yml` does not run it. The engine is gitleaks **8.24.3** on every event. This repository has no `.gitleaks.toml` and no `.gitleaksignore`, so the engine runs its built-in ruleset (`no gitleaks config found in path .gitleaks.toml, using default gitleaks config` in the job log). It would auto-discover either file at the repo root, and a `.gitleaks.toml` without `[extend] useDefault = true` loads only the rules written in it.

| Event | Step | What is scanned |
|-------|------|-----------------|
| `push` to `main` / `develop` | `gitleaks/gitleaks-action` at `e0c47f4f8be36e29cdc102c57e68cb5cbf0e8d1e` (v3.0.0) | `--no-merges --first-parent <first>^..<last>` across the push payload's commits, `git log -1` when the payload holds one commit, and nothing when it holds none |
| `workflow_dispatch` | The same action | No `--log-opts`, so every commit reachable from every branch and tag of the `fetch-depth: 0` checkout |
| `pull_request` | `Install Gitleaks (pull request)`, then `Run Gitleaks over the pull request (Secrets Detection)` | Every commit in `<base>..<head>`, from the event payload's `pull_request.base.sha` and `pull_request.head.sha`, with `--remerge-diff`, which adds what each two-parent merge commit changed itself |

**Engine pin.** The action step sets `GITLEAKS_VERSION: "8.24.3"`. That is the action's own default at the pinned SHA and the version its log named here before the variable was set (`gitleaks version: 8.24.3` on pull request #228's run and on the `push` run that followed, 2026-11-15), so no engine changes. It is set so that a bump of the action SHA cannot move the engine on `push` while pull requests stay on the installed one. The install step carries the same version and `GITLEAKS_SHA256` (`9991e0b2903da4c8f6122b5c3186448b927a5da4deef1fe45271c3793f4ee29c`, the `linux_x64` line of the release's `gitleaks_8.24.3_checksums.txt`), and runs `sha256sum --check --strict` before it unpacks the tarball. A bump moves both versions and the digest together.

**Pull requests.** The two pull-request steps are juniper-data's (juniper-data#530), ported under ruling 10 in section 8 of juniper-ml's `notes/JUNIPER_2026-11-06_JUNIPER-ECOSYSTEM_CURSOR-FLOOD-4-DISPOSITION.md`; the scan step's shell is unchanged. gitleaks-action lists a pull request's commits with one unpaginated request (30 per page, oldest first) and scans `--no-merges --first-parent <page[0]>^..<page[-1]>`: commit 31 onwards is never scanned, and from the page's last commit `--first-parent` drops every commit a merge brought into the branch. Neither loss has happened in this repository. Of the 227 pull requests before this change (#1 to #229, read on 2026-11-15; #97 and #197 are issues), the largest had 8 commits, and in each of the 22 that hold a merge commit every merge's first parent is the pull request's own previous commit, with no side branch of the pull request merged in. What no pull-request scan here saw is what those 25 merge commits changed themselves, because the action passes `--no-merges`: #217 (six commits, three of them merges of `main`) logged `3 commits scanned.`. The scan step:

- refuses a base or head SHA that is not a 40-hex commit in the checkout, before it scans
- logs `Scanning N commit(s) in <base>..<head>; the pull request reports M.`, and warns when N and M differ
- refuses a range that holds an octopus merge, for which git prints no `--remerge-diff` patch
- puts a `git` filter first on the engine's `PATH`, which deletes the `remerge ...` notes git writes into a merge's file headers and exits with `git`'s status; with the notes left in, gitleaks 8.24.3 can report a finding in a merge's own changes as `b/<path>`, or without its commit
- runs the action's detect flags with `--log-opts=--remerge-diff <base>..<head>` and the report at `reports/security/gitleaks.sarif`
- fails the way the action does: a leak (gitleaks exit 2) fails the step with 1, and any other non-zero gitleaks exit fails it with that code

The scan makes no API call and reads no token. A finding is in the step log, with its `Fingerprint:` line, and in the report; the job summary carries the range's commit count and gitleaks' exit code. Gitleaks' own `N commits scanned.` counts only the commits for which `git log -p` printed a patch of a text file that is not a deletion, so it is smaller than N when the range holds clean merges of `main`.

**Reports.** On a pull request the redacted report is `gitleaks.sarif` in the `security-reports` artifact (30 days), beside `bandit.sarif`, pip-audit's `requirements.txt` and `pip-audit.log`. The action's own `gitleaks-results.sarif` artifact is still uploaded on `push` and `workflow_dispatch`, and no longer on a pull request.

**Tests.** `tests/test_gitleaks_pr_scan.py` has 26 cases. Seven read `ci.yml`: the engine version on both paths, the digest and its whole check line, the action's `if` and the workflow's events, the scan's event range and step order, `fetch-depth: 0`, the unit lane's unfiltered `pytest tests/`, the self-test's install after pip-audit, and the wiring that makes a leak fail the required check (the job keeps the name `Security Scans` with no `if` and no `continue-on-error`; the install, the scan and the self-test carry no `continue-on-error`; the self-test's `run:` is exactly the command below; `Upload Security Reports` runs under `if: always()` on `reports/security/`, after the scan). Eleven run the scan step's own `run:` under `bash -e` with a stand-in `gitleaks`, and eight run it with the real engine in a scratch repository. Two lanes run the file. The `unit-tests` job collects all of `tests/` on each leg, where the eight real-engine cases skip with no `gitleaks` on `PATH`. In the `security` job, after pip-audit, `Install the package and its test extra (Gitleaks self-test)` runs `pip install -e ".[test]"` (`tests/conftest.py` imports the package), and the self-test runs the file with `GITLEAKS_PARITY_REQUIRED=1`, which turns a missing binary into a failure:

```bash
GITLEAKS_PARITY_REQUIRED=1 python -m pytest tests/test_gitleaks_pr_scan.py -v -v --timeout=120
```

The binary is the one the action put on `PATH`, or on a pull request the one the install step put there. Locally, set `GITLEAKS_BIN` to a gitleaks 8.24.3 binary. `util/ad-hoc/2026-11-14_verify_gitleaks_pr_scan_tests_are_not_vacuous.py` undoes one property at a time, nearly always by an edit of `ci.yml`, and shows the cases that pin it fail; CI does not call it.

**A finding that is a false positive.** Commit a `.gitleaksignore` at the repo root holding the finding's `Fingerprint:` line as the log prints it, `<40-hex commit>:<file>:<rule>:<line>`, under a comment that names the class. A fingerprint that does not start with a commit is file-scoped and would hide a later secret on that line: never add one.

**Not covered on a pull request**, as before this change: a commit that a force-push removed from the branch before any run scanned it (juniper-data#536 tracks that gap), and whatever a `.gitleaks.toml` or `.gitleaksignore` added by the pull request itself allows, because the scan reads both from the merge checkout. On `push`, the action's `--first-parent` still leaves out the commits a merge commit brought in.

**When a step fails.**

- `Install Gitleaks (pull request)` fails at `sha256sum`: the downloaded tarball does not match `GITLEAKS_SHA256`. After an engine bump, set `GITLEAKS_VERSION` on this step and on the action step, and take the digest from the `linux_x64` line of the new release's `gitleaks_<version>_checksums.txt`, never from the file the runner downloaded.
- The scan fails with `is not a commit in this checkout`: check that the job's checkout still sets `fetch-depth: 0`.
- The scan fails with `octopus merge(s)`: redo the merge as two-parent merges, one branch at a time, and push.
- The self-test errors at setup with `GITLEAKS_PARITY_REQUIRED=1 but no gitleaks binary`: neither path put the binary on `PATH`.

---

## CLI Usage

### Start a Worker

```bash
# Default WebSocket mode
juniper-cascor-worker --server-url ws://192.168.1.10:8200/ws/v1/workers --auth-token my-worker-token

# Legacy mode (deprecated)
juniper-cascor-worker --legacy --manager-host 192.168.1.10 --manager-port 50000 --authkey my-legacy-key --workers 4
```

### CLI Options

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--legacy` | FLAG | `False` | Use deprecated BaseManager path |
| `--server-url` | TEXT | `None` | WebSocket worker endpoint URL |
| `--auth-token` | TEXT | `None` | Token sent in `X-API-Key` header |
| `--heartbeat-interval` | FLOAT | `10.0` | Seconds between heartbeat messages |
| `--tls-cert` | TEXT | `None` | Client certificate path for mTLS |
| `--tls-key` | TEXT | `None` | Client key path for mTLS |
| `--tls-ca` | TEXT | `None` | Custom CA bundle path |
| `--manager-host` | TEXT | `127.0.0.1` | Legacy manager hostname (`--legacy`) |
| `--manager-port` | INTEGER | `50000` | Legacy manager port (`--legacy`) |
| `--authkey` | TEXT | `None` | Legacy auth key (`--legacy`) |
| `--workers` | INTEGER | `1` | Legacy worker process count (`--legacy`) |
| `--mp-context` | CHOICE | `forkserver` | Legacy multiprocessing context (`--legacy`) |
| `--log-level` | LEVEL | unset | Log level: any name of juniper-logging's table, in any case. Unset, `JUNIPER_CASCOR_WORKER_LOG_LEVEL`, then `JUNIPER_LOG_LEVEL`, then `INFO` |
| `--cascor-path` | TEXT | -- | Path to CasCor src directory (added to `sys.path`) |

Signal handling: first SIGINT/SIGTERM triggers graceful shutdown; second forces exit.

> See: [docs/REFERENCE.md](REFERENCE.md#cli-reference) for full CLI reference.

---

## Python API

### WorkerConfig

```python
from juniper_cascor_worker import CascorWorkerAgent, WorkerConfig

config = WorkerConfig(
    server_url="ws://192.168.1.10:8200/ws/v1/workers",
    auth_token="my-worker-token",
)

# Or from environment variables (CASCOR_*)
config = WorkerConfig.from_env()
```

### Worker Lifecycle

```python
import asyncio

agent = CascorWorkerAgent(config)
asyncio.run(agent.run())
```

### Lifecycle States

```
(init) --> configured --> connecting --> registered --> processing --> stopped
             validate()      run()         _register()      loops       stop()
```

> See: [docs/REFERENCE.md](REFERENCE.md#python-api) for full API reference.

---

## Distributed Training Architecture

### How It Works

1. **juniper-cascor** exposes the `/ws/v1/workers` endpoint
2. **juniper-cascor-worker** connects via WebSocket, optionally authenticating with `X-API-Key`
3. The worker receives `task_assign` metadata plus binary tensor frames
4. The worker executes candidate training locally and sends `task_result` plus output tensors
5. Heartbeat messages keep liveness and support reconnect behavior

### Communication Flow

```
juniper-cascor (Server)               juniper-cascor-worker (Remote)
+----------------------------+        +----------------------------+
| /ws/v1/workers endpoint    |        | CascorWorkerAgent          |
| JSON + binary task frames  |<------>| async message + heartbeat  |
| X-API-Key auth             |        | local training execution   |
+----------------------------+        +----------------------------+
       WebSocket (ws:// or wss://)
```

### Multiprocessing Context

| Context | Platform | Notes |
|---------|----------|-------|
| `forkserver` | Linux/macOS | Legacy mode default; safest for most scenarios |
| `spawn` | All | Most portable; slower startup |
| `fork` | Unix only | Fastest; can deadlock with threads (legacy mode) |

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `CASCOR_SERVER_URL` | *(required in default mode)* | WebSocket worker endpoint URL |
| `CASCOR_AUTH_TOKEN` | empty | Token sent in `X-API-Key` header |
| `CASCOR_HEARTBEAT_INTERVAL` | `10.0` | Heartbeat interval in seconds |
| `CASCOR_TLS_CERT` | unset | Client certificate path (mTLS) |
| `CASCOR_TLS_KEY` | unset | Client key path (mTLS) |
| `CASCOR_TLS_CA` | unset | CA bundle path for TLS verification |
| `CASCOR_MANAGER_HOST` | `127.0.0.1` | Manager hostname |
| `CASCOR_MANAGER_PORT` | `50000` | Manager port |
| `CASCOR_AUTHKEY` | *(required)* | Authentication key. No usable default; worker fails validation if unset. `.env.example` leaves it empty, so legacy mode refuses to start until you set one. |
| `CASCOR_NUM_WORKERS` | `1` | Number of worker processes |
| `CASCOR_MP_CONTEXT` | `forkserver` | Multiprocessing start method |

All variables are read by `WorkerConfig.from_env()`.

---

## Error Handling

```
WorkerError (base)
+-- WorkerConnectionError    # Connection or protocol failures
+-- WorkerConfigError        # Invalid configuration
```

| Exception | Raised When |
|-----------|-------------|
| `WorkerConfigError` | Invalid WebSocket URL/scheme/heartbeat/backoff or invalid legacy settings |
| `WorkerConnectionError` | WebSocket connection/reconnect failures, closed socket, or registration problems |
| `WorkerError` | Legacy `CandidateTrainingWorker` import/connect/start failures |

---

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| Authentication fails in default mode | Using old `--api-key` / `CASCOR_API_KEY` names | Use `--auth-token` and `CASCOR_AUTH_TOKEN` |
| Manager flags appear ignored | Running without `--legacy` | Add `--legacy` to enable BaseManager worker path |
| `server_url is required` | Missing worker endpoint in default mode | Set `--server-url` or `CASCOR_SERVER_URL` |
| `WorkerConnectionError` in legacy mode | Manager not running or wrong host/port/authkey | Verify manager settings and `CASCOR_AUTHKEY` match |
| `WorkerError` in legacy mode | CasCor source not on `sys.path` | Use `--cascor-path` CLI flag or install CasCor source |
| `WorkerConfigError` in legacy mode | Invalid port or worker count | Port must be 1-65535, workers must be >= 1 |

---

## CI and Automation Runbook

### GitHub Actions Layout

| Workflow | Trigger | Purpose |
|----------|---------|---------|
| `.github/workflows/ci.yml` | Pushes, pull requests, manual dispatch | Required CI quality gate |
| `.github/workflows/security-scan.yml` | Weekly Monday schedule, manual dispatch | Scheduled Bandit and `pip-audit` scan |
| `.github/workflows/publish.yml` | Published GitHub releases (`v*` tags); `workflow_dispatch` from a release tag (republish only) | Build once, publish that one artifact to TestPyPI, check it by sha256 against TestPyPI's JSON, verify the install in a job that cannot mint a credential, then publish it to PyPI. See [Publishing and Recovery](#publishing-and-recovery) |
| `.github/workflows/claude.yml` | Issue comments, PR review comments, submitted reviews, and issues opened or assigned, when the new text contains `@claude` | GitHub assistant. Contract: [Claude Code workflow](#claude-code-workflow) |

Workflow actions are SHA-pinned with adjacent version comments. For GitHub Actions Dependabot PRs, expect the `uses:` SHA and version comment to move together.

### Publishing and Recovery

`publish.yml` builds once and hands both publish jobs one artifact:

1. `Build and Validate` builds the sdist and wheel (`python -m build`, `twine check`), records their sha256 in `SHA256SUMS` and uploads both as one artifact, `juniper-cascor-worker-dist`, kept 90 days; a re-run attempt reuses that artifact instead of building again. It runs for a published `v*` Release only
2. `Publish to TestPyPI` checks the files against `SHA256SUMS`, uploads them and requires TestPyPI's JSON to list exactly those sha256. It holds `id-token: write` alone and runs nothing else: no checkout, no install
3. `Verify the TestPyPI install`, a job of its own that needs it and holds `contents: read` alone, so nothing in it can mint a credential (ruling 2 of 2026-11-16), installs the version from TestPyPI alone, `--no-deps`, and checks its metadata and that the wheel holds the `juniper_cascor_worker` package, every command run from `$RUNNER_TEMP`, outside any checkout
4. `Publish to PyPI` needs both TestPyPI jobs and waits behind the `pypi` approval. It checks the same files against `SHA256SUMS` and TestPyPI's JSON again, uploads them (trusted publishing / OIDC), then checks PyPI's JSON. Only the jobs that upload hold `id-token: write`

The steps marked `One-artifact publish template`, and the `republish` job, are verbatim copies of juniper-cascor's `publish.yml` (juniper-cascor#763, #767, #777). They read only the workflow `env` values `PUBLISH_PACKAGE`, `PUBLISH_DIST_DIR` and `PUBLISH_TAG_PREFIX`, which is `v` here: this package's release tags are `v<version>`, and the build job's guard repeats the prefix, since a job-level `if:` cannot read `env`. `tests/test_publish_one_artifact.py` pins each copy to juniper-cascor's sha256, taken with every `uses:` line reduced to its action's name, so change them there first. The contract: juniper-cascor's [`docs/ci_cd/MANUAL.md` § One Artifact, Checked Against TestPyPI](https://github.com/pcalnon/juniper-cascor/blob/main/docs/ci_cd/MANUAL.md#one-artifact-checked-against-testpypi).

**A release that did not reach PyPI**: the recovery ladder (ruling of 2026-11-15), in this order ([§ Recovering a Release That Did Not Reach PyPI](https://github.com/pcalnon/juniper-cascor/blob/main/docs/ci_cd/MANUAL.md#recovering-a-release-that-did-not-reach-pypi)):

1. **Republish TestPyPI's files**: `gh workflow run publish.yml --repo pcalnon/juniper-cascor-worker --ref v<version> -f republish_from_testpypi=true`. Only `Republish the tested files (dispatch only)` runs, behind the `pypi` gate; it builds nothing.
   It refuses (ruling 1 of 2026-11-16) unless the tag's newest release run exists and both its TestPyPI jobs, `Publish to TestPyPI` and `Verify the TestPyPI install`, concluded success in their latest attempt. It reads the version from the tag, so a tag that is not `v` followed by the exact version cannot be republished: the job fails without publishing.
2. **If that fails, within 30 days of the release run**: **Re-run failed jobs** on the release run, which reuses the run's artifact.
3. **Otherwise**: cut a new patch version.

When rung 1 refuses, or the release run failed before PyPI:

- **A TestPyPI job failed on index lag** (a JSON check, or the install check, gave up waiting for the index, and its error says so): **Re-run failed jobs** on the release run, within 30 days. A re-run `Publish to TestPyPI` uploads the same bytes from the run's artifact, which the index accepts (HTTP 200 for a byte-identical file), and repeats its check; the install check then runs again.
- **The install check failed for real** (the package does not install or its check fails, and a re-run fails the same way): cut a new patch version. If unsure, re-run the failed jobs first: index lag passes on a re-run, and a real failure repeats. A same-version re-cut cannot fix it, since the index refuses new bytes under a file name it already holds. Never delete and publish a Release again to retry: a re-cut's run becomes the tag's newest release run, TestPyPI refuses its files, and rung 1 then refuses the tag.

A failed `Verify PyPI serves exactly these files` is not in that list: the step runs after the upload, so this run's files are already on PyPI. It has two causes, and they need different fixes:

- **A mismatch** (PyPI lists a file this run did not build, or another sha256): find which upload put it there. Only a new patch version ships tested files under a clean version.
- **The check gave up waiting** (PyPI's JSON did not list the files in time: index lag): **Re-run failed jobs** on the run whose check gave up (the release run, or the republish's dispatch run), within 30 days of that run. The re-run job uploads the same bytes again, which the index accepts, and repeats the check; it waits at the `pypi` gate again, for a fresh approval.

Each rung acts on the workflow as of the tag: a tag cut before juniper-cascor-worker#232 (v0.6.1 and every earlier tag) has no rung 1, and one cut after it but before the port of juniper-cascor#777 runs rung 1 without the check of the release run's TestPyPI jobs.
Never "Re-run all jobs" on a publish run, nor `gh run rerun <id>` without `--failed`. `publish-image.yml` (the GHCR image) fires on the same Release and is not part of this.

### Claude Code workflow

`.github/workflows/claude.yml` is the GitHub `@claude` assistant for this repo. The workflow name is `Claude Code`. The file header says the file is a verbatim drop-in of `juniper-ml/.github/workflows/claude.yml` and that the action invocation needs no per-repo customization. That juniper-ml copy is the declared source of truth.

The workflow subscribes to four events. Job `claude` runs on `ubuntu-latest` when the new text contains `@claude`:

| Event | Subscribed types | `@claude` must appear in |
|-------|------------------|--------------------------|
| `issue_comment` | `created` | comment body |
| `pull_request_review_comment` | `created` | comment body |
| `pull_request_review` | `submitted` | review body |
| `issues` | `opened`, `assigned` | issue title or issue body |

Assigning an issue starts the job when the title or body already contains `@claude`, but that run ends green without invoking Claude: the action's own trigger check reads the title and body only on `opened`, and this workflow sets no `assignee_trigger`. GitHub's `contains` ignores case, so `@Claude` starts the job too. Later edits sit outside the subscribed types (`opened` and `assigned` for issues; `created` for comments; `submitted` for reviews), so changing text after the event does not start another run. A submitted review starts the job when the review body contains `@claude`.

Example mention on an issue or pull request comment:

```text
@claude why does the worker require ws:// or wss:// for server_url?
```

Permissions on the job are `contents: write`, `pull-requests: write`, `issues: write`, `id-token: write`, and `actions: read`. Checkout is SHA-pinned and sets `fetch-depth: 1`, so the run sees the tip commit.

The action step (`id: claude`) passes one input, `anthropic_api_key`, from `secrets.ANTHROPIC_API_KEY`. The workflow header names it as a repository secret. This repository is owned by a user account, so no organization secret reaches it: `ANTHROPIC_API_KEY` has to be a repository secret (list the names with `gh api repos/pcalnon/juniper-cascor-worker/actions/secrets --jq '.secrets[].name'`). The step sets no prompt path, model, or tool allow-list.

The `github-actions` updates in `.github/dependabot.yml` group only `github/codeql-action*`. An `anthropics/claude-code-action` bump therefore opens its own pull request. A healthy bump moves the `uses:` SHA and the adjacent version comment together. The pinned SHA stays in the workflow file.

Local Claude Code session rules (thread handoff, worktrees) live in `AGENTS.md`.

### Required CI Gate

`ci.yml` aggregates these jobs in `required-checks`:

1. `pre-commit` on Python 3.12, 3.13, and 3.14.
2. `docs`, which installs `juniper-doc-tools` / `juniper-ci-tools`, runs `juniper-check-doc-links` with the excludes in `ci.yml` and `--cross-repo skip`, lints workflow script paths, and checks AGENTS.md metadata.
3. `unit-tests` on Linux for Python 3.12, 3.13, and 3.14 plus macOS Python 3.12, and an informational Linux Python 3.15 leg whose failure blocks nothing (phase 1 of the Python 3.15 migration).
4. `integration-tests` on Python 3.12, 3.13, and 3.14, plus an informational Python 3.15 leg whose failure blocks nothing. Failures are reported as warnings during the shakedown cycle.
5. `build`, which builds wheel and sdist artifacts and runs `twine check`.
6. `dependency-docs`, which runs `juniper-generate-dep-docs` and uploads generated dependency files.
7. `security`, which runs Gitleaks, Bandit SARIF upload, `pip-audit`, and the Gitleaks self-test ([Secret scan (Gitleaks)](#secret-scan-gitleaks)).
8. `lockfile-check`, which verifies committed lockfiles still satisfy `pyproject.toml`.

When a PR fails the quality gate, inspect the failed upstream job first; `required-checks` usually only reports the aggregate failure.

### Coverage Gates

The `unit-tests` job enforces two coverage gates:

1. **Aggregate package coverage**: `python -m coverage report --fail-under=${COVERAGE_FAIL_UNDER}`. The default threshold is 80%, and callers may raise it with `COVERAGE_FAIL_UNDER=<n>`.
2. **Per-file / pooled statement coverage**: `juniper-coverage-gap-map --coverage-json reports/coverage.json --enforce` from `juniper-ci-tools>=0.10.0,<0.12.0`. This fails when any source file is below 90% statement coverage or any packaged sub-module is below 95% statement-weighted pooled coverage.

`util/run_coverage.bash` is the local source of truth for reproducing CI. It runs the full test suite, writes `reports/coverage.json`, checks the aggregate threshold, and then runs the per-file gate when `juniper-coverage-gap-map` is installed. If the console script is missing, the local helper prints the `pip install "juniper-ci-tools>=0.10.0,<0.12.0"` hint and skips only the per-file check; CI always installs the tool and treats that gate as blocking.

Use plain `pytest` for narrow debug loops. Do not use a narrowed test selection to approve coverage, because a subset can lower or skew the package/file percentages relative to CI.

### Dependabot Updates

Dependabot is configured in `.github/dependabot.yml`:

| Ecosystem | Schedule | PR Limit | Labels | Commit Prefix |
|-----------|----------|----------|--------|---------------|
| `pip` | Weekly Monday 09:00 America/New_York | 5 | `dependencies`, `security` | `deps` |
| `github-actions` | Weekly Monday | 3 | `dependencies`, `ci` | `ci` |

For GitHub Actions PRs, verify that only the intended `uses:` SHA and version comment changed unless Dependabot explicitly updates multiple actions. For Python dependency PRs, run the affected tests plus the coverage command when dependency behavior could affect task execution.

### Common CI Pitfalls

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| Action version comment disagrees with the SHA | Manual edit or incomplete Dependabot update | Reconcile the `uses:` SHA with the upstream release tag before merging |
| `docs` job fails on an internal link | Renamed or moved markdown target | Install `juniper-doc-tools>=0.1.0,<0.3.0` and run `juniper-check-doc-links` with the same `--exclude` list and `--cross-repo skip` as the `docs` job in `ci.yml` |
| `unit-tests` fails in `juniper-coverage-gap-map --enforce` | A source file dropped below 90% statement coverage or a packaged sub-module dropped below 95% pooled coverage | Run `make coverage` with `juniper-ci-tools` installed, inspect the reported file/module gaps, and add focused tests for uncovered branches |
| Linux torch install differs from macOS | Linux CI uses the CPU-only PyTorch index; macOS uses PyPI | Keep OS-specific torch installation branches in `ci.yml` |
| `security` fails on `pip-audit` after a runner image change | Newly reported dependency or runner-provided package vulnerability | Check the generated requirements file and only add ignores for documented no-fix cases |

---

## Cross-References

- [juniper-cascor-worker REFERENCE.md](REFERENCE.md) -- Full API and CLI reference
- [juniper-cascor-worker QUICK_START.md](QUICK_START.md) -- Getting started guide
- [juniper-cascor-worker AGENTS.md](../AGENTS.md) -- Agent development guide
- [Ecosystem Cheatsheet](https://github.com/pcalnon/juniper-ml/blob/main/notes/DEVELOPER_CHEATSHEET.md) -- Cross-project procedures
- [juniper-cascor-client Cheatsheet](https://github.com/pcalnon/juniper-cascor-client/blob/main/docs/DEVELOPER_CHEATSHEET.md) -- HTTP/WebSocket client
