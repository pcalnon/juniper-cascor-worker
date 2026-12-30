# AGENTS.md - Juniper Cascor Worker

**Project**: juniper-cascor-worker — Distributed CasCor Training Worker
**Repository**: pcalnon/juniper-cascor-worker
**Author**: Paul Calnon
**License**: MIT License
**Version**: 0.10.0
**Python**: >=3.11 (supports 3.11, 3.12, 3.13, 3.14)
**Last Updated**: 2026-12-30

---

## Hazards (resident — do not relocate)

Directives whose **non-application destroys work**. Everything else in this file may be demoted to
`docs/REFERENCE.md` under the memory budget; these may not, because a pointer only helps an agent
that already knows to look. Adding a new hazard here is legitimate — ratchet space out of a
reference section in the same PR rather than waiving the budget gate.

- **Re-run the cross-repo bit-identity check before merging a wire-protocol change.** When the
  cascor server changes the protocol: update the constant in `constants.py` first, then the
  consumers (`worker.py`, `task_executor.py`, `ws_connection.py`), then re-run the check — **a
  mismatch silently breaks worker connectivity**. Nothing in either repo's tests catches it, because
  each side is internally consistent. Full rationale: § Constants.
- **Nothing is ever written under `/tmp`** — no script and, since 2026-10-26, no scratch data
  either: it is an aged tmpfs that deletes files still in use, and scripts left there are
  irrecoverable. Temp files go in the gitignored `tmp/`. Permanent utilities live in `util/`,
  single-use ones in `util/ad-hoc/`. Full rule: § Script Placement.
- **The image is CPU-only by PIN, not by index: torch is pinned to `+cpu` in BOTH `Dockerfile`
  installs, and the lock install carries `--extra-index-url` to the PyTorch CPU index.** An unpinned
  CPU wheel whose own requirements disagree with `requirements-cpu.lock` (torch>=2.13 wants
  setuptools>=77; the lock pins 70.2.0) is silently replaced by the **CUDA build from PyPI** on the
  very next `pip install` -- 3 GB per Pi node, shipped 2026-09-07. Installing the CPU wheel *last* is
  a vacuous fix (the orphaned `nvidia-*`/`triton` wheels stay). `util/check_image_cpu_only.py` asserts
  the contract inside the image; `tests/test_dockerfile_cpu_torch_pin.py` pins Dockerfile ↔ lock ↔
  workflow. Keep `ARG TORCH_VERSION` equal to the lock header's `--override`.

## Quick Reference

### Essential Commands

```bash
# Install in development mode
pip install -e ".[dev]"

# Run all tests
pytest tests/ -v

# CI's tests, as CI runs them: docs/REFERENCE.md § Running Tests Locally
python3 util/run_tests.py

# Reproduce CI coverage gates locally (aggregate + per-file)
make coverage
bash util/run_coverage.bash

# Quick aggregate-only coverage check
pytest tests/ --cov=juniper_cascor_worker --cov-report=term-missing --cov-fail-under=80

# Type checking
mypy juniper_cascor_worker --ignore-missing-imports

# Linting
flake8 juniper_cascor_worker --max-line-length=512
black --check --diff juniper_cascor_worker
isort --check-only --diff juniper_cascor_worker

# Run worker CLI (WebSocket mode — default)
juniper-cascor-worker --server-url ws://host:8200/ws/v1/workers --auth-token <token>

# Run worker CLI (legacy mode — deprecated)
juniper-cascor-worker --legacy --manager-host <host> --manager-port 50000 --authkey <key> --workers 4

# Validate documentation links
juniper-check-doc-links \
  --exclude templates \
  --exclude history \
  --exclude legacy \
  --exclude pull_requests \
  --exclude releases \
  --exclude analysis \
  --exclude fixes \
  --exclude development \
  --exclude CHANGELOG.md \
  --exclude tmp \
  --cross-repo skip

# Run pre-commit hooks
pre-commit run --all-files
```

### Environment Variables

> **CFG-06 (>= 0.4.0)**: canonical names are `JUNIPER_CASCOR_WORKER_*`. Legacy `CASCOR_*` (and `CASCOR_WORKER_*`) names still work via `juniper-config-tools.env_with_legacy_alias` but emit one `DeprecationWarning` per process — see [§ Legacy env-var names](#legacy-env-var-names) below for the legacy → canonical mapping.

#### WebSocket Mode (Default)

| Variable | Description | Default |
|----------|-------------|---------|
| `JUNIPER_CASCOR_WORKER_SERVER_URL` | WebSocket endpoint URL (`ws://` or `wss://`) | *(required)* |
| `JUNIPER_CASCOR_WORKER_AUTH_TOKEN` | Token sent as `X-API-Key` header | empty |
| `JUNIPER_CASCOR_WORKER_HEARTBEAT_INTERVAL` | Heartbeat interval in seconds | `10.0` |
| `JUNIPER_CASCOR_WORKER_TASK_TIMEOUT` | Max seconds for a single training task | `3600.0` |
| `JUNIPER_CASCOR_WORKER_TLS_CERT` | Client certificate path (mTLS) | unset |
| `JUNIPER_CASCOR_WORKER_TLS_KEY` | Client private key path (mTLS) | unset |
| `JUNIPER_CASCOR_WORKER_TLS_CA` | Custom CA bundle path | unset |
| `JUNIPER_CASCOR_WORKER_HEALTH_PORT` | In-process HTTP health server port | `8210` |
| `JUNIPER_CASCOR_WORKER_HEALTH_BIND` | In-process HTTP health server bind address | `127.0.0.1` |

#### Legacy Mode (Deprecated)

| Variable | Description | Default |
|----------|-------------|---------|
| `JUNIPER_CASCOR_WORKER_MANAGER_HOST` | Manager hostname | `127.0.0.1` |
| `JUNIPER_CASCOR_WORKER_MANAGER_PORT` | Manager port | `50000` |
| `JUNIPER_CASCOR_WORKER_AUTHKEY` | Authentication key | *(required)* |
| `JUNIPER_CASCOR_WORKER_NUM_WORKERS` | Number of worker processes | `1` |
| `JUNIPER_CASCOR_WORKER_MP_CONTEXT` | Multiprocessing context (`forkserver`/`spawn`/`fork`) | `forkserver` |

#### Legacy env-var names

Pre-CFG-06 deployments using the bare `CASCOR_*` (or partial-scope `CASCOR_WORKER_*`) prefix still work — `juniper_cascor_worker.config._resolve` (which delegates to `juniper_config_tools.env_with_legacy_alias`) emits a `DeprecationWarning` naming both old and new names on first use of each legacy var. Mapping:

| Legacy name | Canonical name (>= 0.4.0) |
|---|---|
| `CASCOR_SERVER_URL` | `JUNIPER_CASCOR_WORKER_SERVER_URL` |
| `CASCOR_AUTH_TOKEN` | `JUNIPER_CASCOR_WORKER_AUTH_TOKEN` |
| `CASCOR_API_KEY` | `JUNIPER_CASCOR_WORKER_AUTH_TOKEN` (second legacy alias — dual-fallback preserved) |
| `CASCOR_HEARTBEAT_INTERVAL` | `JUNIPER_CASCOR_WORKER_HEARTBEAT_INTERVAL` |
| `CASCOR_TASK_TIMEOUT` | `JUNIPER_CASCOR_WORKER_TASK_TIMEOUT` |
| `CASCOR_TLS_CERT` | `JUNIPER_CASCOR_WORKER_TLS_CERT` |
| `CASCOR_TLS_KEY` | `JUNIPER_CASCOR_WORKER_TLS_KEY` |
| `CASCOR_TLS_CA` | `JUNIPER_CASCOR_WORKER_TLS_CA` |
| `CASCOR_WORKER_HEALTH_PORT` | `JUNIPER_CASCOR_WORKER_HEALTH_PORT` |
| `CASCOR_WORKER_HEALTH_BIND` | `JUNIPER_CASCOR_WORKER_HEALTH_BIND` |
| `CASCOR_MANAGER_HOST` | `JUNIPER_CASCOR_WORKER_MANAGER_HOST` |
| `CASCOR_MANAGER_PORT` | `JUNIPER_CASCOR_WORKER_MANAGER_PORT` |
| `CASCOR_AUTHKEY` | `JUNIPER_CASCOR_WORKER_AUTHKEY` |
| `CASCOR_NUM_WORKERS` | `JUNIPER_CASCOR_WORKER_NUM_WORKERS` |
| `CASCOR_MP_CONTEXT` | `JUNIPER_CASCOR_WORKER_MP_CONTEXT` |

### Key Files

What each package module, config file, doc, helper script and CI workflow is for. Moved to [`docs/REFERENCE.md` § Key Files Reference](docs/REFERENCE.md#key-files-reference) — read it when working on this area.

---

## Project Overview

What the worker is, its two operating modes, dependencies, and the dynamic imports it needs from the cascor source. Moved to [`docs/REFERENCE.md` § Project Overview Reference](docs/REFERENCE.md#project-overview-reference) — read it when working on this area.

## Application Architecture

The worker's process model, lease lifecycle, and how it attaches to a cascor run. Moved to [`docs/REFERENCE.md` § Application Architecture Reference](docs/REFERENCE.md#application-architecture-reference) — read it when working on this area.

## Public API

Every public entry point, its signature, and the exception it raises. Moved to [`docs/REFERENCE.md` § Public API Reference](docs/REFERENCE.md#public-api-reference) — read it when working on this area.

## CLI Reference

Every CLI flag, its default, and the behaviour it selects. Moved to [`docs/REFERENCE.md` § Worker CLI Flag Reference](docs/REFERENCE.md#worker-cli-flag-reference) — read it when working on this area.

## Directory Layout

The annotated source tree, with the purpose of every package and key module. Moved to [`docs/REFERENCE.md` § Directory Layout Reference](docs/REFERENCE.md#directory-layout-reference) — read it when working on this area.

## Script Placement

**Permanent utilities** live in `util/`. **Single-use / temporary / unfinished scripts** go in `util/ad-hoc/` (create on first use). See [`util/ad-hoc/README.md`](util/ad-hoc/README.md) for the per-script header / lifecycle conventions.

`/tmp/` is **prohibited** as the home for any script that produces, modifies, or analyzes repository content. `/tmp/` is reaped when sessions / sandboxes / containers end, and scripts placed there are lost (irrecoverable). Since 2026-10-26 it is no scratch *workspace* either: nothing is written there at all (next section).

This is an ecosystem-wide rule restated in the parent `Juniper/AGENTS.md` "Cross-Project Conventions" section. Motivating incident: irrecoverable loss of `phase4_consolidate.py` and `v2_citation_validate.py` from the juniper-ml requirements-snapshot effort.

### Temporary files: `tmp/`, never `/tmp` (mandatory)

**No file is ever written under `/tmp`** (nor `/var/tmp`) by this repo's scripts, tests, tools, services, sessions
or agents (Overtoad directive, 2026-10-26). On the Linux host `/tmp` is a tmpfs that `systemd-tmpfiles-clean` ages
daily (`q /tmp 1777 root root 10d`): a file untouched for ten days is deleted while still in use, and a reboot
erases the rest. In the week to 2026-10-26 it emptied a live test stack's pid files and venv three times. macOS
ages `/tmp` too.

- This repo's temp root is its gitignored `tmp/`. `TMPDIR` points at the **primary** checkout's (it outlives any
  worktree); a worktree-isolated session writes its own scratch files into its worktree's `tmp/`.
- Sessions get `TMPDIR` from the juniper-ml launcher and a user-level SessionStart hook, so `tempfile`, `mktemp` and
  pytest's `tmp_path` follow it.
- In code: never a `/tmp/...` literal and never `${TMPDIR:-/tmp}`; tests use `tmp_path`; state another process must
  find (pid files, run directories) lives at a fixed path under the primary's `tmp/` or `~/.local/state/`, never one
  derived from `TMPDIR`.
- Out of scope: GitHub-hosted CI runners and a container's own `/tmp`.
- Ecosystem rule and rationale: `juniper-ml/notes/JUNIPER_2026-10-26_JUNIPER-ECOSYSTEM_REPO-TMP-DIRECTORY-CONVENTION.md`.
- **The Overtoad rulings, 2026-10-26** (canonical: the note above): `juniper-check-doc-links` passes `--exclude tmp` and a
  local Docker build's `.dockerignore` lists `tmp/`; pytest does not ignore it (no `norecursedirs`, `--ignore` or
  `collect_ignore` names it). Full-tree repo copies and log-file copies may live there.
  - A script that counts matches with `grep` or `find` chooses its scope deliberately: the repo with its `tmp/`
    excluded, or `tmp/` alone; it searches both only for a stated edge case that needs both. Existing counting
    scripts are to be modified to make that choice explicit, not left to `.gitignore` or a tool's defaults.
  - **Retention.** A file a work arc writes to `tmp/` is kept until it is no longer needed, no work arc (its own
    included) uses it, and it is no longer needed for documentation or reference, and, where needed, until it has
    been archived in an appropriate non-temporary directory. Only then may it be deleted.

---

## Constants

Every previously inline literal in `worker.py`, `task_executor.py`, `ws_connection.py`, `config.py`, and `cli.py` is centralized in `juniper_cascor_worker/constants.py`. Application code imports from this module rather than embedding literals.

### Categories

| Prefix / Group | Examples | Purpose |
|----------------|----------|---------|
| `MSG_TYPE_*` | `MSG_TYPE_REGISTER='register'`, `MSG_TYPE_HEARTBEAT='heartbeat'`, `MSG_TYPE_TASK_ASSIGN`, `MSG_TYPE_TASK_RESULT`, `MSG_TYPE_TOKEN_REFRESH`, `MSG_TYPE_ERROR`, `MSG_TYPE_CONNECTION_ESTABLISHED`, `MSG_TYPE_REGISTRATION_ACK`, `MSG_TYPE_RESULT_ACK` | WebSocket wire-protocol message-type discriminators — **must remain bit-identical** to the cascor server's `MessageType(StrEnum)` |
| `BINARY_FRAME_*` | `BINARY_FRAME_DTYPE_ENCODING='utf-8'`, `BINARY_FRAME_HEADER_LENGTH_FORMAT='<I'`, `BINARY_FRAME_HEADER_LENGTH_BYTES=4` | Binary frame header format used by `BinaryFrame.encode/decode` — must remain bit-identical to the server's struct format |
| `AUTH_*` | `AUTH_HEADER_NAME='X-API-Key'`, `AUTH_TOKEN_ENV_VAR` | Auth header / env var names |
| Defaults | Worker concurrency, timeout, backoff, heartbeat tuning, task queue sizes | Default values for `WorkerConfig` fields and CLI flag defaults |
| Env var names | `ENV_*` | All environment variables `WorkerConfig.from_env()` reads |

### Alignment with `juniper-cascor`

The cascor server is the canonical source for the wire protocol. Wave 5 verified that:

- All 6 `MSG_TYPE_*` values exactly equal `MessageType[NAME].value` in `juniper-cascor/src/api/workers/protocol.py`.
- `BINARY_FRAME_DTYPE_ENCODING`, `BINARY_FRAME_HEADER_LENGTH_FORMAT`, and `BINARY_FRAME_HEADER_LENGTH_BYTES` exactly match the server's hardcoded `'utf-8'`, `'<I'`, and `4`-byte struct header.
- `AUTH_HEADER_NAME` matches the literal `"X-API-Key"` checked by the server's `APIKeyHeader`.

### Modifying

When the cascor server changes the wire protocol:

1. Update the constant in `constants.py` first
2. Update the consuming code (worker.py, task_executor.py, ws_connection.py)
3. Re-run the cross-repo bit-identity check from the project roadmap before merging — a mismatch silently breaks worker connectivity

---

## Test Details

Per-suite detail: what each test file covers and the marker it carries. Moved to [`docs/REFERENCE.md` § Test Details Reference](docs/REFERENCE.md#test-details-reference) — read it when working on this area.

## CI/CD

### Main Pipeline (`.github/workflows/ci.yml`)

**Triggers**: Push to `main`/`develop`/`feature/**/`/`fix/**/`, all PRs, manual dispatch.

| Job | Python | Description |
|-----|--------|-------------|
| **pre-commit** | 3.12, 3.13, 3.14 | Run all pre-commit hooks (parallel matrix) |
| **docs** | 3.14 | Run `juniper-check-doc-links`, workflow path lint, and AGENTS.md lints |
| **async-route-audit** | 3.14 | Run Ruff ASYNC checks against worker code |
| **unit-tests** | 3.12, 3.13, 3.14; 3.15 informational (never blocks) | Unit tests with aggregate coverage enforcement |
| **integration-tests** | 3.12, 3.13, 3.14; 3.15 informational (never blocks) | Integration-marker test pass (soft-failed by required-checks during shakedown) |
| **build** | 3.14 | Build wheel + sdist, verify package metadata |
| **dependency-docs** | 3.14 | Generate dependency documentation |
| **security** | 3.14 | Gitleaks, Bandit SARIF, pip-audit |
| **lockfile-check** | 3.14 | Verify committed lockfiles still satisfy `pyproject.toml` |
| **required-checks** | -- | Aggregates all job results (single pass/fail) |
| **notify-downstream** | -- | Notify dependent repos of changes |

### Security Scanning (`.github/workflows/security-scan.yml`)

**Schedule**: Weekly (Monday 06:00 UTC) and manual dispatch. Runs Bandit and pip-audit. Gitleaks runs only in `ci.yml`'s `security` job.

### Publishing (`.github/workflows/publish.yml`)

**Trigger**: GitHub release (`v*` tags). Publishes to PyPI via trusted publishing (OIDC, no stored credentials).
It builds **once**, and TestPyPI then PyPI upload that one artifact, each checked by sha256 against TestPyPI's JSON (juniper-cascor's template, pinned by `tests/test_publish_one_artifact.py`); the install check runs in a job of its own, `Verify the TestPyPI install`, which cannot mint a credential, and PyPI's job needs it.
A release that did not reach PyPI: dispatch `publish.yml` from its tag with `-f republish_from_testpypi=true` (only tags after v0.6.1 carry the job; it refuses unless the tag's newest release run passed both TestPyPI jobs); then **Re-run failed jobs** (within 30 days; also the fix for a TestPyPI job that failed on index lag); then a new patch version, the only fix for a real install-check failure; never "Re-run all jobs".
Details: [`docs/DEVELOPER_CHEATSHEET.md` § Publishing and Recovery](docs/DEVELOPER_CHEATSHEET.md#publishing-and-recovery).

### Sequence Safety (Required) — `sequence-safety.yml` + `main-verify.yml`

Two workflows fanned out from the juniper-ml sequence-safety rollout (Wave-2). Both consume the AST symbol-loss and docs deletion-magnitude screens from the published `juniper-ci-tools>=0.11.1,<0.12.0` package (console scripts `juniper-symbol-loss-check` and `juniper-docs-additions-check`) — the single source of truth, no inline copy.

| Workflow | Trigger | Role |
|----------|---------|------|
| `sequence-safety.yml` | `pull_request` (main/develop) | Per-PR **required** check `Sequence Safety`: screens base..HEAD and uploads the `sequence-safety-report` artifact. The Overtoad labels `allow-symbol-loss` / `docs-rewrite` demote a FAIL to WARN-only (`--advisory`, exit 0 unless a test is lost), which greens that PR's check; the `Allow-Symbol-Loss:` / `Allow-Docs-Rewrite:` commit trailers are the main waivers. |
| `main-verify.yml` | `push` (main) + dispatch | Post-merge, bypass-proof net: per-SHA and no-cancel so every merge is screened, catch-up base sweeps `[skip ci]` windows, and a failure upserts one stable-title tracking issue per red streak. Screens-only — the regression battery is deferred. |

Symbol scope is `juniper_cascor_worker/**/*.py` + `tests/**/*.py` (the worker's Python surface); the docs screen uses the universal default (`AGENTS.md` + `docs/**/*.md` + `notes/**/*.md`).
`Sequence Safety` is a **required** status check in ruleset `juniper-cascor-worker-rules` (id `14250447`), but it sits outside `ci.yml`'s Quality Gate `needs:` (a `needs:` entry can only name a job in the same workflow), so a green Quality Gate does not mean mergeable.
`main-verify.yml` runs after the merge, so it is not a PR status check, and only the commit trailers clear it (a label does not); on a squash merge, carry them into the squash commit message.
Live list: `gh api repos/pcalnon/juniper-cascor-worker/rulesets/14250447 --jq '.rules[] | select(.type=="required_status_checks") | .parameters.required_status_checks[].context'`.

### Pre-commit Hooks

| Hook | Purpose |
|------|---------|
| Black | Code formatting (line-length=512) |
| isort | Import sorting (black profile) |
| Flake8 | Linting (line-length=512) |
| MyPy | Static type checking (--ignore-missing-imports) |
| Bandit | Security scanning (skips B101, B311 in tests) |
| ShellCheck | Shell script linting |
| yamllint | YAML validation |
| markdownlint | Markdown formatting |
| SOPS | Blocks unencrypted `.env` files |
| check-yaml/toml/json | Config file syntax |
| check-merge-conflict | Prevents unresolved markers |
| detect-private-key | Blocks committed private keys |

---

### PR base-branch guard (required check)

`.github/workflows/pr-base-branch-guard.yml` fails any PR whose base branch is not the
default branch. Its job name -- **`Guard PR base branch`** -- is a **required status check**
in this repo's ruleset, so renaming the job or deleting the file makes `main` unmergeable
until the context is un-required first.

**What it protects against.** A PR based on another feature branch can squash-merge into
that branch, stranding its content off `main` behind a green **MERGED** badge. It has
happened three times in this ecosystem (`juniper-recurrence#7`/`#8`, `juniper-canopy#365`).

**Why it matters more than it looks.** Both rulesets here are scoped to `~DEFAULT_BRANCH`, so
a PR whose base is a feature branch is governed by **no ruleset at all** -- it has zero
required status checks and merges clean with nothing having run:

```bash
gh api repos/pcalnon/<repo>/rules/branches/feature%2Fanything --jq length   # -> 0
gh api repos/pcalnon/<repo>/rules/branches/main               --jq length   # -> 9
```

This workflow carries no `branches:` filter, so it is the **only** check that runs on such a
PR. It cannot block the merge there -- no ruleset applies -- but it turns a silent merge into
a visibly red one.

**If it fails.** Re-open the work against the default branch. The house practice is
**close and re-open** a fresh PR titled `[retarget #NNN]`. Retargeting in place is *not*
sufficient on its own: every `ci*.yml` here uses the default `pull_request` types
`[opened, synchronize, reopened]`, which exclude `edited`, so a retarget re-runs this guard
and nothing else -- the PR stays blocked on its other required contexts until a push or a
close/re-open.

**`stacked-pr` label.** Silences this guard for a deliberate stack. It does **not** make the
PR mergeable into `main`, and it does **not** re-land the stack -- do that separately.

Rollout and rationale: [juniper-ml#434](https://github.com/pcalnon/juniper-ml/issues/434).

## Resource Locations

Task-to-document routing table: which doc or note to consult for each kind of task. Moved to [`docs/REFERENCE.md` § Resource Locations Reference](docs/REFERENCE.md#resource-locations-reference) — read it when working on this area.

## Ecosystem Context

Part of the Juniper ecosystem. See the parent directory's `CLAUDE.md` at `/home/pcalnon/Development/python/Juniper/CLAUDE.md` for the full project map, dependency graph, shared conventions, and conda environment details.

### Position in Dependency Graph

```text
juniper-ml[worker] --> juniper-cascor-worker --WebSocket--> juniper-cascor (server)
```

The worker does **not** import juniper-data, juniper-cascor, or juniper-canopy as Python packages. It communicates with juniper-cascor exclusively via WebSocket (or legacy BaseManager) protocol.

### Ecosystem Compatibility

| juniper-data | juniper-cascor | juniper-cascor-worker | juniper-canopy |
|---|---|---|---|
| 0.4.x | 0.3.x | 0.3.x | 0.2.x |

---

## Worktree Procedures (Mandatory — Task Isolation)

> **OPERATING INSTRUCTION**: All feature, bugfix, and task work SHOULD use git worktrees for isolation. Worktrees keep the main working directory on the default branch while task work proceeds in a separate checkout.

### What This Is

Git worktrees allow multiple branches of a repository to be checked out simultaneously in separate directories. For the Juniper ecosystem, all worktrees are centralized in **`/home/pcalnon/Development/python/Juniper/worktrees/`** using a standardized naming convention.

The full setup and cleanup procedures are defined in:

- **`notes/WORKTREE_SETUP_PROCEDURE.md`** — Creating a worktree for a new task
- **`notes/WORKTREE_CLEANUP_PROCEDURE_V2.md`** — Merging, removing, and pushing after task completion (V2 — fixes CWD-trap bug)

Read the appropriate file when starting or completing a task.

### Worktree Directory Naming

Format: `<repo-name>--<branch-name>--<YYYYMMDD-HHMM>--<short-hash>`

Example: `juniper-cascor-worker--feature--add-gpu-support--20260225-1430--047c3f61`

- Slashes in branch names are replaced with `--`
- All worktrees reside in `/home/pcalnon/Development/python/Juniper/worktrees/`

### When to Use Worktrees

| Scenario | Use Worktree? |
| -------- | ------------- |
| Feature development (new feature branch) | **Yes** |
| Bug fix requiring a dedicated branch | **Yes** |
| Quick single-file documentation fix on main | No |
| Exploratory work that may be discarded | **Yes** |
| Hotfix requiring immediate merge | **Yes** |

### Quick Reference

The setup and cleanup command sequences (the two procedure notes above are the full source). Moved to [`docs/REFERENCE.md` § Worktree Quick Reference](docs/REFERENCE.md#worktree-quick-reference) — read it when working on this area.

### Rules

- **Centralized location**: All worktrees go in `/home/pcalnon/Development/python/Juniper/worktrees/`. Never create worktrees inside the repo directory.
- **Clean before you start**: Ensure the main working directory is clean before creating a worktree.
- **Push before you merge**: Always push the working branch to remote before merging (backup).
- **Prune after cleanup**: Run `git worktree prune` after removing a worktree to clean metadata.
- **Do not leave stale worktrees**: Clean up worktrees promptly after merging.

---

## Thread Handoff (Mandatory — Replaces Thread Compaction)

> **CRITICAL OPERATING INSTRUCTION**: Thread handoff MUST be performed instead of thread compaction. This section defines mandatory behavior that overrides Claude Code's default compaction process.

### What This Is

When a long-running conversation approaches context limits, Claude Code normally performs **thread compaction** — summarizing prior context to free token capacity. This introduces information loss. Instead, Claude Code instances working on this project MUST perform a **proactive thread handoff**: transferring a curated, high-signal summary to a fresh thread with full context capacity.

The full handoff protocol is defined in **`notes/THREAD_HANDOFF_PROCEDURE.md`**. Read that file when a handoff is triggered.

### When to Trigger a Handoff

**Automatic trigger (pre-compaction threshold):** Initiate a thread handoff when token utilization reaches **95% to 99%** of the level at which thread compaction would normally be triggered.

**Additional triggers**:

| Condition | Indicator |
| --------- | --------- |
| **Context saturation** | Thread has performed 15+ tool calls or edited 5+ files |
| **Phase boundary** | A logical phase of work is complete |
| **Degraded recall** | Re-reading a file already read, or re-asking a resolved question |
| **Multi-module transition** | Moving between major components |
| **User request** | User says "hand off", "new thread", or similar |

**Do NOT handoff** when:

- The task is nearly complete (< 2 remaining steps)
- The current thread is still sharp and producing correct output
- The work is tightly coupled and splitting would lose critical in-flight state

### How to Execute a Handoff

1. **Checkpoint**: Inventory what was done, what remains, what was discovered, and what files are in play
2. **Compose the handoff goal**: Write a concise, actionable summary (see templates in `notes/THREAD_HANDOFF_PROCEDURE.md`)
3. **Present to user**: Output the handoff goal to the user and recommend starting a new thread with that goal as the initial prompt
4. **Include verification commands**: Always specify how the new thread should verify its starting state
5. **State git status**: Mention branch, staged files, and any uncommitted work

### Rules

- **This is not optional.** Every Claude Code instance on this project must follow these rules.
- **Handoff early, not late.** A handoff at 70% context usage is better than compaction at 95%.
- **Do not duplicate CLAUDE.md content** in the handoff goal — the new thread reads CLAUDE.md automatically.
- **Be specific** in the handoff goal: include file paths, decisions made, and test status.
