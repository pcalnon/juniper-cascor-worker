# Reference

## juniper-cascor-worker Technical Reference

**Version:** 0.1.0
**Status:** Active
**Last Updated:** November 29, 2026
**Project:** Juniper - Distributed CasCor Training Worker

---

## Table of Contents

- [Python API](#python-api)
- [CLI Reference](#cli-reference)
- [WorkerConfig](#workerconfig)
- [Exception Hierarchy](#exception-hierarchy)
- [Worker Lifecycle by Mode](#worker-lifecycle-by-mode)
- [Environment Variables](#environment-variables)
- [Directory Layout Reference](#directory-layout-reference)
- [Application Architecture Reference](#application-architecture-reference)
- [Public API Reference](#public-api-reference)
- [Test Details Reference](#test-details-reference)
- [Worker CLI Flag Reference](#worker-cli-flag-reference)
- [Worktree Quick Reference](#worktree-quick-reference)
- [Key Files Reference](#key-files-reference)
- [Troubleshooting](#troubleshooting)
- [Running Tests Locally](#running-tests-locally)
- [Test Markers and Commands](#test-markers-and-commands)

---

## Python API

### Import

```python
from juniper_cascor_worker import (
    CascorWorkerAgent,
    CandidateTrainingWorker,
    WorkerConfig,
)
```

### CascorWorkerAgent (Default WebSocket Worker)

| Method | Returns | Description |
|--------|---------|-------------|
| `__init__(config)` | `None` | Validate WebSocket config and initialize worker identity/state |
| `run()` | `Coroutine[None]` | Connect with retry, register worker, run message + heartbeat loops |
| `stop()` | `None` | Signal graceful shutdown of the async run loop |

### CandidateTrainingWorker (Legacy, Deprecated)

| Method | Returns | Description |
|--------|---------|-------------|
| `__init__(config=None)` | `None` | Validate legacy config and initialize multiprocessing worker manager |
| `connect()` | `None` | Connect to remote `CandidateTrainingManager` |
| `start(num_workers=None)` | `None` | Spawn local worker processes |
| `stop(timeout=None)` | `None` | Gracefully stop all workers (sends sentinels, waits, terminates) |
| `disconnect()` | `None` | Stop workers (if running) and release all resources |
| `is_running` (property) | `bool` | `True` if any worker process is alive |
| `worker_count` (property) | `int` | Count of alive worker processes |

**Legacy Context Manager:**

```python
with CandidateTrainingWorker(config) as worker:
    worker.start()
    # Auto-calls disconnect() on exit
```

---

## CLI Reference

### Command

```
juniper-cascor-worker [OPTIONS]        # WebSocket mode (default)
juniper-cascor-worker --legacy [OPTIONS]
```

### Options

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--legacy` | FLAG | `False` | Use deprecated BaseManager worker mode |
| `--server-url` | TEXT | `None` | WebSocket endpoint URL (fallback: `CASCOR_SERVER_URL`) |
| `--auth-token` | TEXT | `None` | Token used for `X-API-Key` header (fallback: `CASCOR_AUTH_TOKEN`) |
| `--heartbeat-interval` | FLOAT | `10.0` | Heartbeat interval in seconds (WebSocket mode) |
| `--tls-cert` | TEXT | `None` | Client cert path for mTLS (WebSocket mode) |
| `--tls-key` | TEXT | `None` | Client key path for mTLS (WebSocket mode) |
| `--tls-ca` | TEXT | `None` | CA bundle path for TLS verification (WebSocket mode) |
| `--manager-host` | TEXT | `127.0.0.1` | Legacy manager hostname (`--legacy`) |
| `--manager-port` | INTEGER | `50000` | Legacy manager port (`--legacy`) |
| `--authkey` | TEXT | `None` | Legacy auth key (`--legacy`, fallback: `CASCOR_AUTHKEY`) |
| `--workers` | INTEGER | `1` | Legacy worker process count (`--legacy`) |
| `--mp-context` | CHOICE | `forkserver` | Legacy multiprocessing context (`forkserver`, `spawn`, `fork`) |
| `--log-level` | LEVEL | unset | Log level, in any case: `TRACE`, `VERBOSE`, `DEBUG`, `INFO`, `STATUS`, `AUDIT`, `WARNING`, `ERROR`, `CRITICAL`, `FATAL`. Unset, the environment decides, then `INFO` ([Logging](#logging)) |
| `--cascor-path` | TEXT | -- | Path to CasCor src directory (added to `sys.path`) |

### Signal Handling

| Signal | First | Second |
|--------|-------|--------|
| SIGINT / SIGTERM | Graceful shutdown (`stop()` / shutdown flag) | Forced exit (`sys.exit(1)`) |

---

## WorkerConfig

### Constructor Parameters

| Parameter | Type | Default | Mode | Description |
|-----------|------|---------|------|-------------|
| `server_url` | `str` | `""` | WebSocket | Server endpoint (`ws://` or `wss://`) |
| `auth_token` | `str` | `""` | WebSocket | Token mapped to `X-API-Key` header |
| `heartbeat_interval` | `float` | `10.0` | WebSocket | Heartbeat interval in seconds (`> 0`) |
| `reconnect_backoff_base` | `float` | `1.0` | WebSocket | Initial reconnect delay (`> 0`) |
| `reconnect_backoff_max` | `float` | `60.0` | WebSocket | Maximum reconnect delay |
| `tls_cert` | `str \| None` | `None` | WebSocket | Client cert path (mTLS) |
| `tls_key` | `str \| None` | `None` | WebSocket | Client private key path (mTLS) |
| `tls_ca` | `str \| None` | `None` | WebSocket | Custom CA bundle path |
| `manager_host` | `str` | `"127.0.0.1"` | Legacy | Manager hostname |
| `manager_port` | `int` | `50000` | Legacy | Manager port (1-65535) |
| `authkey` | `str` | `""` | Legacy | Manager auth key (required in legacy mode) |
| `num_workers` | `int` | `1` | Legacy | Number of worker processes (`>= 1`) |
| `task_queue_timeout` | `float` | `5.0` | Legacy | Queue poll timeout in seconds |
| `stop_timeout` | `int` | `10` | Legacy | Graceful stop timeout in seconds |
| `mp_context` | `str` | `"forkserver"` | Legacy | Multiprocessing start method |

### Methods

| Method | Returns | Description |
|--------|---------|-------------|
| `from_env()` (classmethod) | `WorkerConfig` | Create config from `CASCOR_*` environment variables |
| `validate(legacy=False)` | `None` | Validate mode-specific config; raises `WorkerConfigError` on invalid values |
| `address` (property) | `tuple[str, int]` | `(manager_host, manager_port)` |

### Multiprocessing Context

| Value | Platform | Notes |
|-------|----------|-------|
| `forkserver` | Linux/macOS | Default for legacy mode; safest for most scenarios |
| `spawn` | All | Most portable; slower startup |
| `fork` | Unix | Fastest; can deadlock with threads |

---

## Exception Hierarchy

```
WorkerError (base)
├── WorkerConnectionError    # Connection or protocol failures
└── WorkerConfigError        # Invalid configuration
```

### Import

```python
from juniper_cascor_worker import (
    WorkerError,
    WorkerConnectionError,
    WorkerConfigError,
)
```

### When Raised

| Exception | Raised By |
|-----------|-----------|
| `WorkerConfigError` | `WorkerConfig.validate()` -- invalid `server_url`, heartbeat/backoff, or legacy manager settings |
| `WorkerConnectionError` | WebSocket connect/reconnect errors, closed connection, or registration failure |
| `WorkerError` | Legacy worker import/connect/start failures |

---

## Project Overview Reference

Relocated verbatim from `AGENTS.md` (P3 of the shared-session-memory plan) so it is read on demand rather than loaded into every session.

`juniper-cascor-worker` is a distributed candidate training worker for the JuniperCascor neural network platform. It connects to a JuniperCascor training server and processes candidate training tasks on remote hardware.

### Two Operating Modes

- **WebSocket mode** (default, since 0.2.0): Connects via WebSocket to the `/ws/v1/workers` endpoint. Async, no pickle, JSON + binary tensor framing.
- **Legacy mode** (deprecated since 0.3.0): Connects via Python's `multiprocessing.managers.BaseManager`. Emits `DeprecationWarning`.

### Dependencies

| Library | Version | Purpose |
|---------|---------|---------|
| `numpy` | `>=1.24.0` | Array operations, tensor encoding/decoding |
| `torch` | `>=2.0.0` | Neural network activations, tensor operations |
| `websockets` | `>=11.0` | Async WebSocket client |

#### Dynamic Imports (Required on Worker Machine)

The worker dynamically imports from the JuniperCascor source:

| Import | Source | Used By |
|--------|--------|---------|
| `candidate_unit.candidate_unit.CandidateUnit` | juniper-cascor | `task_executor.py` |
| `cascade_correlation.cascade_correlation.CandidateTrainingManager` | juniper-cascor | `worker.py` (legacy only) |
| `cascade_correlation.cascade_correlation.CascadeCorrelationNetwork` | juniper-cascor | `worker.py` (legacy only) |

The cascor source must be on `sys.path` via `--cascor-path <path>` CLI flag or pre-installed in the environment.

---

---

## Worker Lifecycle by Mode

### WebSocket Mode (Default)

```
1. Configure:  WorkerConfig(server_url=..., auth_token=...)
                └─ validate(legacy=False)

2. Run:        asyncio.run(CascorWorkerAgent(config).run())
                └─ Connects to /ws/v1/workers (with retry)
                └─ Waits for connection_established
                └─ Sends register and waits for registration_ack

3. Process:    heartbeat loop + message loop
                └─ Receives task_assign + binary tensors
                └─ Executes training task
                └─ Sends task_result + binary tensors

4. Stop:       SIGINT/SIGTERM or agent.stop()
                └─ Closes connection and exits run loop
```

### Legacy Mode (`--legacy`, Deprecated)

```
1. Configure:  WorkerConfig(manager_host=..., authkey=..., num_workers=...)
                └─ validate(legacy=True)

2. Connect:    CandidateTrainingWorker.connect()
                └─ Imports CasCor codebase
                └─ Connects to CandidateTrainingManager

3. Start:      worker.start(num_workers=4)
                └─ Spawns daemon worker processes

4. Stop:       worker.stop(timeout=10) + worker.disconnect()
```

---

## Environment Variables

| Variable | Default | Mode | Used By | Description |
|----------|---------|------|---------|-------------|
| `CASCOR_SERVER_URL` | `""` | WebSocket | `WorkerConfig.from_env()` / CLI fallback | Worker endpoint URL |
| `CASCOR_AUTH_TOKEN` | `""` | WebSocket | `WorkerConfig.from_env()` / CLI fallback | Token sent as `X-API-Key` |
| `CASCOR_HEARTBEAT_INTERVAL` | `"10.0"` | WebSocket | `WorkerConfig.from_env()` | Heartbeat interval in seconds |
| `CASCOR_TLS_CERT` | unset | WebSocket | `WorkerConfig.from_env()` | Client cert path |
| `CASCOR_TLS_KEY` | unset | WebSocket | `WorkerConfig.from_env()` | Client key path |
| `CASCOR_TLS_CA` | unset | WebSocket | `WorkerConfig.from_env()` | CA bundle path |
| `CASCOR_MANAGER_HOST` | `"127.0.0.1"` | Legacy | `WorkerConfig.from_env()` | Manager hostname |
| `CASCOR_MANAGER_PORT` | `"50000"` | Legacy | `WorkerConfig.from_env()` | Manager port |
| `CASCOR_AUTHKEY` | `""` | Legacy | `WorkerConfig.from_env()` / CLI fallback | Manager authentication key |
| `CASCOR_NUM_WORKERS` | `"1"` | Legacy | `WorkerConfig.from_env()` | Number of worker processes |
| `CASCOR_MP_CONTEXT` | `"forkserver"` | Legacy | `WorkerConfig.from_env()` | Multiprocessing method |

`CASCOR_API_KEY` is deprecated in worker docs and codepaths. Use `CASCOR_AUTH_TOKEN`.

### Logging

The CLI sets logging up through [juniper-logging](https://pypi.org/project/juniper-logging/)
(`cli.configure_logging`), on the root logger. Each setting is decided by the first of these that
holds a value: the flag (level only), `JUNIPER_CASCOR_WORKER_LOG_<PARAM>`, `JUNIPER_LOG_<PARAM>`,
then the default. An unknown value stops the worker at startup with exit code 2 and names the
variable; it is never read as `INFO`.

| Setting | Flag | Variables | Default |
|---------|------|-----------|---------|
| Level | `--log-level` | `JUNIPER_CASCOR_WORKER_LOG_LEVEL`, `JUNIPER_LOG_LEVEL` | `INFO` |
| Mode | none | `JUNIPER_CASCOR_WORKER_LOG_MODE`, `JUNIPER_LOG_MODE` | `12factor` under Kubernetes, in a container, or in a systemd unit whose output goes to the journal; `custom` elsewhere |
| Format | none | `JUNIPER_CASCOR_WORKER_LOG_FORMAT`, `JUNIPER_LOG_FORMAT` | `text` (or `json`) |
| Console | none | `JUNIPER_CASCOR_WORKER_LOG_CONSOLE`, `JUNIPER_LOG_CONSOLE` | `true` (custom mode only) |
| Directory | none | `JUNIPER_CASCOR_WORKER_LOG_DIR`, `JUNIPER_LOG_DIR` | `$XDG_STATE_HOME/juniper/cascor-worker/logs` (`~/.local/state/...` when unset; `~/Library/Logs/Juniper/cascor-worker` on macOS) |
| File | none | `JUNIPER_CASCOR_WORKER_LOG_FILE`, `JUNIPER_LOG_FILE` | `cascor-worker.{pid}.log` |

- **`12factor` mode** writes every record, one line each, to stdout and opens no file.
- **`custom` mode** writes the process's own file in the directory and, unless the console is off,
  stdout. A directory that cannot be written does not stop the worker: it says so once on stderr.
- The first record names the mode, format, level, directory and file.
- With juniper-logging 0.1.x, a shell that merely inherited systemd's `INVOCATION_ID` or
  `JOURNAL_STREAM` (an IDE terminal, an agent session) also defaults to `12factor`; from 0.2.0 only a
  journal-connected stream does. Set the mode variable to be independent of both.

**systemd units.** `scripts/juniper-cascor-worker.service` is a user unit: it runs in `12factor` mode and the journal keeps its records
(`journalctl --user -u juniper-cascor-worker`). `scripts/juniper-cascor-worker@.service` is a system unit whose instance is the account it runs as
(`juniper-cascor-worker@alice`); it appends stdout and stderr to `/var/log/juniper/juniper-cascor-worker.log`. Create that directory before the first
start, as the unit's header shows: systemd opens the file before it creates `LogsDirectory`, and the start fails with status
`209/STDOUT` otherwise. Nothing rotates the file. Both units set `JUNIPER_CASCOR_WORKER_LOG_MODE`; a value in `.env` overrides it.

**Candidates.** A `CandidateUnit` logs through juniper-cascor-model's own logger. The worker passes
it one setting, the level: the root logger's effective level, whichever route set it. A level the
candidate's logger has no name for (`AUDIT`, or a number between two table levels) becomes the next
level above it. Its mode, directory and file come from juniper-cascor-model's own variables
(`JUNIPER_CASCOR_LOG_MODE`, `JUNIPER_CASCOR_LOG_DIR`, ...), so `JUNIPER_CASCOR_WORKER_LOG_MODE` alone
does not move them; `JUNIPER_LOG_MODE` sets both.

A program that hosts `CascorWorkerAgent` itself, without the CLI, configures logging itself;
`cli.configure_logging(level, **settings)` is available to it and forwards `settings`
(`class_settings`, `app_config`, `project_config`, `mode`, `directory`, ...) to
`juniper_logging.configure`.

---

## Directory Layout Reference

Relocated verbatim from `AGENTS.md` (P3 of the shared-session-memory plan) so it is read on demand rather than loaded into every session.

```text
juniper-cascor-worker/
+-- AGENTS.md                           # Development operations manual (this file)
+-- CLAUDE.md -> AGENTS.md              # Symlink for Claude Code
+-- CHANGELOG.md                        # Version history (0.1.0 through 0.3.0)
+-- LICENSE                             # MIT License
+-- README.md                           # Package overview and quick-start
+-- pyproject.toml                      # Build config, dependencies, tool settings
+-- .pre-commit-config.yaml             # Pre-commit hooks (22 hook instances)
+-- .markdownlint.yaml                  # Markdown linting rules
+-- .sops.yaml                          # SOPS config for secrets encryption
+-- juniper_cascor_worker/              # Main package
|   +-- __init__.py                     # Public API exports
|   +-- py.typed                        # PEP 561 type marker
|   +-- cli.py                          # CLI entry point
|   +-- config.py                       # WorkerConfig dataclass
|   +-- constants.py                    # Wire-protocol message types, defaults, env var names
|   +-- worker.py                       # CascorWorkerAgent + CandidateTrainingWorker
|   +-- ws_connection.py                # WebSocket connection management
|   +-- task_executor.py                # Training task execution
|   +-- exceptions.py                   # Custom exceptions
+-- tests/                              # Test suite (pytest, 80% coverage)
|   +-- __init__.py
|   +-- conftest.py                     # Shared fixtures (valid_config)
|   +-- test_cli.py                     # CLI argument parsing, mode dispatch, signals
|   +-- test_config.py                  # WorkerConfig validation, env var loading
|   +-- test_worker.py                  # CandidateTrainingWorker (legacy) tests
|   +-- test_worker_agent.py            # CascorWorkerAgent tests
|   +-- test_task_executor.py           # Task execution with mocked cascor
|   +-- test_ws_connection.py           # WebSocket connection, TLS, retry
+-- docs/                               # User documentation
|   +-- DOCUMENTATION_OVERVIEW.md       # Navigation guide
|   +-- QUICK_START.md                  # 5-minute getting started
|   +-- REFERENCE.md                    # Complete API/CLI reference
|   +-- DEVELOPER_CHEATSHEET.md         # Quick-reference for dev tasks
+-- notes/                              # Development/planning documents
|   +-- WORKTREE_SETUP_PROCEDURE.md     # Creating a git worktree
|   +-- WORKTREE_CLEANUP_PROCEDURE_V2.md  # Merging and cleanup (V2)
|   +-- THREAD_HANDOFF_PROCEDURE.md     # Thread handoff protocol
|   +-- PRE_COMMIT_REMEDIATION_PLAN.md  # Pre-commit troubleshooting
|   +-- PIP_DEPENDENCY_FILE_HEADER.md
|   +-- CONDA_DEPENDENCY_FILE_HEADER.md
|   +-- juniper-cascor-worker_OTHER_DEPENDENCIES.md
|   +-- history/                        # Archived procedure versions
|   +-- pull_requests/                  # PR tracking documents
+-- util/
|   +-- run_coverage.bash               # Local coverage-gate helper
|   +-- test_installed_wheel.bash       # Tests on the installed wheel, only $HOME writable
|   +-- ad-hoc/README.md                # Temporary script conventions
+-- scripts/                            # Operator/systemd helpers
|   +-- juniper-cascor-worker-ctl       # Worker service control helper
|   +-- juniper-cascor-worker.service   # systemd user unit
|   +-- juniper-cascor-worker@.service  # systemd system unit; logs to /var/log/juniper
+-- .github/
    +-- workflows/
    |   +-- ci.yml                      # Main CI pipeline
    |   +-- sequence-safety.yml         # Per-PR required sequence-safety net
    |   +-- main-verify.yml             # Post-merge bypass-proof screen net
    |   +-- security-scan.yml           # Weekly security scanning
    |   +-- publish.yml                 # PyPI publishing (OIDC)
    +-- dependabot.yml                  # Automated dependency updates
```

---

---

## Application Architecture Reference

Relocated verbatim from `AGENTS.md` (P3 of the shared-session-memory plan) so it is read on demand rather than loaded into every session.

### Communication Flow

```text
juniper-cascor (Server)               juniper-cascor-worker (Remote)
+----------------------------+        +----------------------------+
| /ws/v1/workers endpoint    |        | CascorWorkerAgent          |
| JSON + binary task frames  |<------>| async message + heartbeat  |
| X-API-Key auth             |        | local training execution   |
+----------------------------+        +----------------------------+
       WebSocket (ws:// or wss://)
```

### Worker Lifecycle

```text
(init) --> configured --> connecting --> registered --> processing --> stopped
             validate()      run()         _register()      loops       stop()
```

### Message Protocol

- **Control messages**: JSON (type, worker_id, task_id, status, capabilities)
- **Tensor data**: Binary frames — `struct`-encoded shape, dtype, then raw numpy data
- **Message types**: `task_assign`, `heartbeat`, `result_ack`, `registration`
- **`candidate_weight_selection`** (juniper-cascor's design note 2026-12-24 §11.6): `register` capabilities list the values the installed juniper-cascor-model applies (`["last", "best"]` when its `CandidateUnit` takes `CandidateUnit__weight_selection`, `["last"]` when it does not, `[]` when it does not import). A `task_assign`'s `training_params` may carry the value; absent means `"last"`. The worker passes it to `CandidateUnit` explicitly, fails a task whose value its model cannot apply, and reports the value it applied in the `task_result` (a failed task reports none). cascor sends a pool to remote workers only when every registered worker lists the pool's value, and drops a result that reports another.

### Module Dependency Graph

```text
cli.py
  |-- config.py
  |-- worker.py
  |   |-- config.py
  |   |-- exceptions.py
  |   |-- ws_connection.py
  |   |   +-- exceptions.py
  |   +-- task_executor.py
  |       +-- candidate_unit (external, cascor codebase)
  +-- exceptions.py
```

### Task Execution Pipeline

1. Receives `task_assign` message with candidate data + training parameters
2. Imports `CandidateUnit` from cascor codebase (dynamic import)
3. Resolves activation function (sigmoid/tanh/relu)
4. Creates `CandidateUnit` instance, converts numpy tensors to torch
5. Calls `candidate.train_detailed()` producing a `TrainingResult`
6. Extracts correlation, epochs_completed, trained weights
7. Converts result tensors back to numpy, returns (result_dict, tensor_dict)

---

---

## Public API Reference

Relocated verbatim from `AGENTS.md` (P3 of the shared-session-memory plan) so it is read on demand rather than loaded into every session.

### Exports (`juniper_cascor_worker/__init__.py`)

```python
from juniper_cascor_worker import (
    CascorWorkerAgent,        # WebSocket worker (default)
    CandidateTrainingWorker,  # Legacy worker (deprecated)
    WorkerConfig,             # Configuration dataclass
    WorkerError,              # Base exception
    WorkerConnectionError,    # Connection/protocol failures
    WorkerConfigError,        # Invalid configuration
    __version__,              # "0.3.0"
)
```

### CascorWorkerAgent (WebSocket — Default)

| Method | Description |
|--------|-------------|
| `__init__(config: WorkerConfig)` | Validate WebSocket config, initialize worker identity and state |
| `async run()` | Connect with retry, register, run message + heartbeat loops |
| `stop()` | Signal graceful shutdown |

**Features**: TLS/mTLS support, capability reporting (CPU cores, GPU, versions), task isolation via threading, exponential backoff reconnection.

### CandidateTrainingWorker (Legacy — Deprecated)

| Method | Description |
|--------|-------------|
| `__init__(config: WorkerConfig)` | Validate legacy config, init multiprocessing manager |
| `connect()` | Connect to remote `CandidateTrainingManager` |
| `start(num_workers=None)` | Spawn local worker processes |
| `stop(timeout=None)` | Gracefully stop workers |
| `disconnect()` | Stop workers and release resources |
| `is_running` (property) | True if any worker process alive |
| `worker_count` (property) | Count of alive worker processes |

Supports context manager protocol (`with CandidateTrainingWorker(config) as worker:`).

### WorkerConfig

| Method | Description |
|--------|-------------|
| `from_env()` (classmethod) | Create config from `CASCOR_*` environment variables |
| `validate(legacy=False)` | Validate config for the selected mode; raises `WorkerConfigError` |
| `address` (property) | Returns `(manager_host, manager_port)` tuple (legacy) |

See **Environment Variables** table above for all fields and defaults.

### Exception Hierarchy

```text
WorkerError (base)
+-- WorkerConnectionError    # Connection/protocol failures
+-- WorkerConfigError        # Invalid configuration
```

---

---

## Test Details Reference

Relocated verbatim from `AGENTS.md` (P3 of the shared-session-memory plan) so it is read on demand rather than loaded into every session.

### Test Framework

- **Framework**: pytest >=7.0.0
- **Async**: pytest-asyncio >=0.21.0
- **Coverage**: pytest-cov aggregate `fail_under=80` plus per-file/pool gate in CI
- **Timeout**: 30 seconds per test

### Test Markers

```python
@pytest.mark.unit         # Unit tests
@pytest.mark.integration  # Integration tests (requires live manager)
```

### Test Files

| File | Purpose |
|------|---------|
| `tests/conftest.py` | Shared fixtures (`valid_config`) |
| `tests/test_cli.py` | CLI argument parsing, WebSocket/legacy mode dispatch, signal handling |
| `tests/test_config.py` | WorkerConfig validation, environment variable loading, error cases |
| `tests/test_worker.py` | CandidateTrainingWorker lifecycle (legacy) |
| `tests/test_worker_agent.py` | CascorWorkerAgent registration, heartbeat, task handling, binary framing |
| `tests/test_task_executor.py` | Task execution with mocked cascor imports |
| `tests/test_ws_connection.py` | WebSocket connect, retry, TLS, binary frames |
| `tests/test_run_tests.py` | `util/run_tests.py`, the local test runner, against the real workflows; see [Running Tests Locally](#running-tests-locally) |

### Coverage

Reproduce the CI coverage gates locally (full suite):

```bash
make coverage                 # convenience wrapper
bash util/run_coverage.bash   # source of truth (mirrors .github/workflows/ci.yml)
```

Gates:

- **Aggregate**: 80% package coverage by default (`coverage report --fail-under=${COVERAGE_FAIL_UNDER}`); override with `COVERAGE_FAIL_UNDER=<n>`.
- **Per-file / pooled statement coverage**: CI installs `juniper-ci-tools>=0.10.0,<0.12.0` and runs `juniper-coverage-gap-map --coverage-json reports/coverage.json --enforce`, failing when any source file is below 90% statement coverage or any packaged sub-module is below 95% statement-weighted pooled coverage.

`util/run_coverage.bash` writes `reports/coverage.json` and runs both gates locally when `juniper-coverage-gap-map` is installed. If the tool is missing, the helper prints the install hint and skips only the per-file gate; CI always treats the per-file gate as blocking. The script runs the full suite by design so percentages match CI; for a narrower debug loop use plain `pytest`.

`python3 util/run_tests.py unit` runs the same two gates with the commands `ci.yml` runs: see [Running Tests Locally](#running-tests-locally).

---

---

## Worker CLI Flag Reference

Relocated verbatim from `AGENTS.md` (P3 of the shared-session-memory plan) so it is read on demand rather than loaded into every session.

```text
juniper-cascor-worker [OPTIONS]
```

### Mode Selection

| Flag | Description |
|------|-------------|
| `--legacy` | Use deprecated BaseManager worker mode |

### WebSocket Mode Flags (Default)

| Flag | Default | Description |
|------|---------|-------------|
| `--server-url TEXT` | `JUNIPER_CASCOR_WORKER_SERVER_URL` | WebSocket endpoint (e.g., `ws://host:8200/ws/v1/workers`) |
| `--auth-token TEXT` | `JUNIPER_CASCOR_WORKER_AUTH_TOKEN` | Token for `X-API-Key` authentication |
| `--heartbeat-interval FLOAT` | `10.0` | Heartbeat interval in seconds |
| `--tls-cert PATH` | unset | Client certificate path (mTLS) |
| `--tls-key PATH` | unset | Client key path (mTLS) |
| `--tls-ca PATH` | unset | CA certificate path |

**Note**: `--api-key` is accepted as a compatibility alias for `--auth-token`.

### Legacy Mode Flags (Deprecated)

| Flag | Default | Description |
|------|---------|-------------|
| `--manager-host TEXT` | `127.0.0.1` | Manager hostname |
| `--manager-port INT` | `50000` | Manager port (1-65535) |
| `--authkey TEXT` | `JUNIPER_CASCOR_WORKER_AUTHKEY` | Authentication key (required) |
| `--workers INT` | `1` | Number of worker processes |
| `--mp-context CHOICE` | `forkserver` | Multiprocessing context (`forkserver`/`spawn`/`fork`) |

### Shared Flags

| Flag | Default | Description |
|------|---------|-------------|
| `--log-level LEVEL` | unset | `TRACE`, `VERBOSE`, `DEBUG`, `INFO`, `STATUS`, `AUDIT`, `WARNING`, `ERROR`, `CRITICAL`, `FATAL`, in any case. Unset, the environment decides, then `INFO` ([Logging](#logging)) |
| `--cascor-path PATH` | unset | Path to CasCor src directory (added to `sys.path`) |

### Signal Handling

- First `SIGINT`/`SIGTERM`: Graceful shutdown
- Second `SIGINT`/`SIGTERM`: Forced exit (`sys.exit(1)`)

---

---

## Resource Locations Reference

Relocated verbatim from `AGENTS.md` (P3 of the shared-session-memory plan) so it is read on demand rather than loaded into every session.

When working on this project, consult these resources based on task type:

| Task | Resource |
|------|----------|
| API or CLI details | `docs/REFERENCE.md` |
| Getting started / setup | `docs/QUICK_START.md` |
| Common dev tasks | `docs/DEVELOPER_CHEATSHEET.md` |
| Doc navigation | `docs/DOCUMENTATION_OVERVIEW.md` |
| Creating a worktree | `notes/WORKTREE_SETUP_PROCEDURE.md` |
| Finishing a task | `notes/WORKTREE_CLEANUP_PROCEDURE_V2.md` |
| Thread handoff | `notes/THREAD_HANDOFF_PROCEDURE.md` |
| Pre-commit issues | `notes/PRE_COMMIT_REMEDIATION_PLAN.md` |
| Non-pip dependencies | `notes/juniper-cascor-worker_OTHER_DEPENDENCIES.md` |
| Full project context | `/home/pcalnon/Development/python/Juniper/CLAUDE.md` |

---

---

## Worktree Quick Reference

Relocated verbatim from `AGENTS.md` on 2026-10-26, to pay for the resident `/tmp` rule's section, so it is read on demand rather than loaded into every session.

**Setup** (full procedure in `notes/WORKTREE_SETUP_PROCEDURE.md`):

```bash
cd /home/pcalnon/Development/python/Juniper/juniper-cascor-worker
git fetch origin && git checkout main && git pull origin main
BRANCH_NAME="feature/my-task"
git branch "$BRANCH_NAME" main
REPO_NAME=$(basename "$(pwd)")
SAFE_BRANCH=$(echo "$BRANCH_NAME" | sed 's|/|--|g')
WORKTREE_DIR="/home/pcalnon/Development/python/Juniper/worktrees/${REPO_NAME}--${SAFE_BRANCH}--$(date +%Y%m%d-%H%M)--$(git rev-parse --short=8 HEAD)"
git worktree add "$WORKTREE_DIR" "$BRANCH_NAME"
cd "$WORKTREE_DIR"
```

**Cleanup** (full procedure in `notes/WORKTREE_CLEANUP_PROCEDURE_V2.md`):

```bash
# Phase 1: Push current work
cd "$OLD_WORKTREE_DIR" && git push origin "$OLD_BRANCH"
# Phase 2: Create new worktree BEFORE removing old (prevents CWD-trap)
git fetch origin
git worktree add "$NEW_WORKTREE_DIR" -b "$NEW_BRANCH" origin/main
cd "$NEW_WORKTREE_DIR"
# Phase 3: Create PR (do NOT merge directly to main)
gh pr create --base main --head "$OLD_BRANCH" --title "<title>" --body "<body>"
# Phase 4: Cleanup
git worktree remove "$OLD_WORKTREE_DIR"
git branch -d "$OLD_BRANCH"
git worktree prune
```

---

## Key Files Reference

Relocated verbatim from `AGENTS.md` § Quick Reference → Key Files (2026-10-26, to keep the always-loaded file under its memory budget when the Overtoad's revised `tmp/` counting ruling landed) so it is read on demand rather than loaded into every session.

| File | Purpose |
|------|---------|
| `juniper_cascor_worker/cli.py` | CLI entry point (`main`) — dispatches to WebSocket or legacy mode |
| `juniper_cascor_worker/__init__.py` | Package init — exports public API |
| `juniper_cascor_worker/config.py` | `WorkerConfig` dataclass with validation and env var loading |
| `juniper_cascor_worker/worker.py` | `CascorWorkerAgent` (WebSocket) + `CandidateTrainingWorker` (legacy) |
| `juniper_cascor_worker/ws_connection.py` | `WorkerConnection` — WebSocket lifecycle, TLS, reconnection |
| `juniper_cascor_worker/task_executor.py` | `execute_training_task()` — CandidateUnit training pipeline |
| `juniper_cascor_worker/exceptions.py` | Exception hierarchy: `WorkerError`, `WorkerConnectionError`, `WorkerConfigError` |
| `juniper_cascor_worker/py.typed` | PEP 561 type marker |
| `pyproject.toml` | Package config, dependencies, tool settings |
| `CHANGELOG.md` | Version history (0.1.0 through 0.3.0) |
| `docs/REFERENCE.md` | Complete API and CLI reference |
| `docs/QUICK_START.md` | 5-minute install and run guide |
| `docs/DEVELOPER_CHEATSHEET.md` | Quick-reference for common dev tasks |
| `util/run_coverage.bash` | Local helper that mirrors the CI aggregate coverage gate |
| `util/test_installed_wheel.bash [--python VERSION] [--gpu]` | The suite against the installed wheel in a container where only `$HOME` is writable; CI runs it on x86-64 and arm64. `--gpu` runs it on the host's NVIDIA GPU with the CUDA torch, a download of several GB; no CI runner has a GPU, so run it by hand. Needs Docker, but no NVIDIA container runtime |
| `util/run_tests.py` | Local test runner: CI's test lanes with CI's commands (see [Running Tests Locally](#running-tests-locally)) |
| `.pre-commit-config.yaml` | Pre-commit hook configuration |
| `.github/workflows/ci.yml` | CI/CD pipeline |
| `.github/workflows/sequence-safety.yml` | Per-PR **required** sequence-safety screens (symbol-loss + docs) from `juniper-ci-tools` |
| `.github/workflows/main-verify.yml` | Post-merge bypass-proof sequence-safety net (screens-only; catch-up base) |

---

## Troubleshooting

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| `server_url is required` | Missing WebSocket endpoint | Set `--server-url` or `CASCOR_SERVER_URL` |
| `server_url must start with ws:// or wss://` | Incorrect URL scheme | Use a WebSocket URL |
| Server rejects authentication | Using old option names | Use `--auth-token` / `CASCOR_AUTH_TOKEN` |
| Legacy manager options not taking effect | `--legacy` not provided | Add `--legacy` when using BaseManager path |
| `authkey is required` in legacy mode | Missing `--authkey` / `CASCOR_AUTHKEY` | Provide legacy auth key explicitly |

---

## Running Tests Locally

`util/run_tests.py` runs any subset of this repo's tests with the commands CI runs. It reads them from the workflows on every run, so it cannot drift from CI. It installs nothing: install the `[test]` extra (`pip install -e ".[test]"`) into the environment you run it with. The extra carries `juniper-ci-tools>=0.10.0,<0.12.0`, which is both the runner's engine and the per-file gate; without it the script prints the `pip install` that adds it and exits `3`.

**torch.** `unit-tests` installs torch before `.[test]`: the CPU build from `https://download.pytorch.org/whl/cpu`, pinned to the Dockerfile's `ARG TORCH_VERSION` (on macOS, that version from PyPI). In an environment without torch, a bare `pip install -e ".[test]"` on Linux installs the package's `torch>=2.10.0` from PyPI instead, which is the CUDA build. Install torch the way CI does, or use an environment that already has it. The runner cannot evaluate CI's pin, which a shell variable carries, so a lane runs with the environment's torch, and the preflight checks only that torch is installed and meets that floor. When torch is missing, its install hint repeats the pin as the workflow writes it (`torch==${TORCH_VERSION}`), which pip cannot install: use CI's command instead.

```bash
python3 util/run_tests.py                       # what a pull request gates on: unit-tests and integration-tests
python3 util/run_tests.py unit                  # the unit tests, then the coverage floor and the per-file gate
python3 util/run_tests.py config -- -x -vv      # tests/test_config.py alone (gates off); after -- goes to pytest
python3 util/run_tests.py --changed             # the lanes and test files the branch touches (vs origin/main)
python3 util/run_tests.py --failed              # the failures of the last run, again
python3 util/run_tests.py --help                # every selector, option and exit code
```

**Lanes.** Each lane is a workflow job that runs pytest, named by its job id:

| Selector | What it runs |
|---|---|
| `unit-tests` (`unit`) | `ci.yml`'s unit tests: pytest on `tests/` with coverage, then `coverage report --fail-under=${COVERAGE_FAIL_UNDER}` (80, from the workflow's `env:`) and `juniper-coverage-gap-map --enforce`. `tests` names it too |
| `integration-tests` (`integration`) | `ci.yml`'s `-m integration` run: `tests/test_integration_ws_server.py`, against an in-process `websockets` server on a loopback port. Exit 5 (no tests collected) passes, as the step's `rc=$?` rule makes it pass in CI |
| `security` | optional: the `Security Scans` job's test step, `tests/test_gitleaks_pr_scan.py` with `GITLEAKS_PARITY_REQUIRED=1`, which makes its skip a failure. Needs the gitleaks binary on `PATH`, or named by `GITLEAKS_BIN`. The job's Gitleaks, Bandit and pip-audit scans are left out: they run no test, and pre-commit runs Bandit locally. The preflight also checks the scanners the job installs (`bandit[sarif]`, `pip-audit`, `setuptools>=82`): a left-out step's installs still count, as CI makes them before the test step |
| `slow-or-integration-tests` (`slow-or-integration`) | optional: `scheduled-tests.yml`'s nightly `-m integration` run, which CI never runs on a pull request. Its step has no exit-5 rule, so a run that collects no test fails, as it does in CI |
| `all` (the default) | `unit-tests` and `integration-tests`: every lane a pull request gates on that the `[test]` extra can run |
| `optional` | `security` and `slow-or-integration-tests`; each runs only when named |
| `unittest` | every suite a workflow runs with `python3 -m unittest`: none today, as every test here is pytest's |

A test file under `tests/` can be named by path, file name or stem (`tests/test_config.py`, `test_config.py`, `test_config`, `config`), by a glob (`'*image*'`), or narrowed to a class or test (`tests/test_cli.py::TestCLISignalHandler`, or `tests.test_cli.TestCLISignalHandler`). `unit-tests`' pytest then runs on it alone, with the coverage gates off.

**How a lane is read.** A job's steps that run pytest, `coverage report` or a command given `--coverage-json` are its commands. `--list` names every other step as left out, and a left-out step that runs a test is refused instead, so no test is dropped unseen. The runner expands `${{ env.NAME }}`, `$NAME` and `${NAME}` from the workflow's, the job's and the step's `env:` blocks, runs each step with those variables set, and reads the rc-capture idiom (`set +e`, the command, `rc=$?`, `if [ "$rc" = "5" ]; then exit 0; fi`, `exit "$rc"`) as "exit 5 passes". A command it still cannot run without a shell is a usage error that names the step: teach the runner that shape in the same change.

**How it runs.** Every selected job runs (CI stops at the first failure), each step in its own process group with stdin from /dev/null, `-j auto` jobs at a time. A job that fails alongside others is re-run alone, and passes as `RERUN-PASS` if it then passes. Each child gets `PYTHONPATH` set to this checkout, so a lane tests this checkout's code: the preflight refuses a lane whose package would import from somewhere else, and names any missing requirement with the `pip install` that adds it. `TMPDIR` is never the system temp directory, `DISPLAY` and `WAYLAND_DISPLAY` are removed, and the D-Bus session address points nowhere. The coverage data, every `--cov-report` file and the `--junitxml` report go to the run directory, never into the checkout's `reports/`, where CI writes them.

| Option | Effect |
|---|---|
| `-k EXPR` | only tests whose name matches (pytest `-k` / unittest `-k`; repeatable). Turns the coverage gates off |
| `--changed`, `--base REF` | add what the branch touches, against the merge base with `--base` (default `origin/main`): each gating lane whose workflow, installed package, `pyproject.toml` or test directory a changed file is in, else the test files that name a changed file |
| `--failed`, `--lf` | add the jobs that failed or timed out in the last recorded run of this checkout |
| `-l`, `--list` | list what the selectors select, the steps left out and why a lane is optional, and exit |
| `-j N`, `--jobs N` | jobs at once (`auto`: half the CPUs, at most 8). `-j 1` runs them in order |
| `-x`, `--fail-fast` | start nothing new after the first failure |
| `--timeout SECONDS` | per step (default 900; `0`: none); the step's process group is killed when it expires |
| `--no-rerun` | do not re-run a failed job alone |
| `--no-coverage` | run pytest without coverage and skip the coverage gates |
| `--python PATH` | the interpreter for every command (default: the one running the script), for example `"$VIRTUAL_ENV/bin/python"` |
| `-n`, `--dry-run` | print the environment, the preflight and every command; run and write nothing |
| `--clean-env` | also remove `CLAUDE*`, `JUNIPER_*` and `WTC_*` variables from the children, as on a CI runner |
| `--tmpdir DIR` | the children's `TMPDIR` (default: the inherited one, else the primary checkout's `tmp/`) |
| `-s`, `--stream` | show each step's output live (the default when one job is selected) |
| `-q`, `--quiet` | print only failures and the summary |
| `--tail N` | lines of a failing step's output to print (default 30) |
| `--color WHEN` | `auto`, `always` or `never` |
| `--log-dir DIR` | where run directories go |
| `--checkout DIR` | the checkout to test (default: the one holding the script) |

Arguments after `--` go to the runner of the selected jobs (`-- -x -vv` for pytest).

**Records.** Each run writes one log per step, `summary.json` (schema 1) and `summary.txt` under the primary checkout's `tmp/run-tests/<checkout name>/<UTC stamp>/`, with a `latest` link, and each lane's coverage data, coverage reports and JUnit XML beside its logs. Nothing is pruned.

**Exit codes.** `0` passed; `1` a job failed or timed out; `2` a usage error, or a workflow the runner cannot read; `3` nothing failed, but a lane could not run (UNAVAILABLE); `5` `-k` matched no test; `130` interrupted.

`util/run_tests.py` is a thin spec over the shared engine, `juniper_ci_tools.run_tests` (juniper-ci-tools 0.10, whose canonical home is juniper-ml's `juniper-ci-tools/` tree). The spec declares this repo's lane strategies, the `OPT_IN` table and the `--help` text as a `RepoSpec`; everything that runs is the engine's. `tests/test_run_tests.py` pins the spec against the real workflows and this section, through the engine's public API only, and the `unit-tests` job collects it with the rest of `tests/`. The engine's own suite is juniper-ml's `juniper-ci-tools/tests/test_run_tests.py`. The `[test]` extra and the two later `juniper-ci-tools` installs in jobs that install it (the per-file gate's, and `dependency-docs`') ask for the same range, the script's `ENGINE_REQUIREMENT`, so no later step replaces the engine a job's tests ran with; `util/run_coverage.bash`'s install hint asks for it too. `util/run_coverage.bash` (`make coverage`) still reproduces the two coverage gates on its own.

---

## Test Markers and Commands

### Running Tests

```bash
python3 util/run_tests.py           # CI's test lanes, as CI runs them: see Running Tests Locally
pytest tests/ -v                    # All tests
pytest tests/ -m unit -v            # Unit tests only
make coverage                        # Full CI coverage gates
bash util/run_coverage.bash          # Same as make coverage
pytest tests/ --cov=juniper_cascor_worker --cov-report=term-missing --cov-fail-under=80  # Quick aggregate check
```

### Coverage Gate

CI coverage enforcement is aggregate:

- `coverage report --fail-under=${COVERAGE_FAIL_UNDER}` checks package coverage. The default threshold is 80%.

`make coverage` and `bash util/run_coverage.bash` run the full suite because narrowed selections do not reproduce CI percentages. CI also produces JUnit, XML coverage, and HTML coverage artifacts; the local helper focuses on the aggregate gate developers need before pushing.
### Coverage Gates

CI coverage enforcement is additive:

- `coverage report --fail-under=${COVERAGE_FAIL_UNDER}` checks aggregate package coverage. The default threshold is 80%.
- `juniper-coverage-gap-map --coverage-json reports/coverage.json --enforce` checks `reports/coverage.json` for at least 90% statement coverage in each source file and at least 95% statement-weighted pooled coverage in each packaged sub-module.

`make coverage` and `bash util/run_coverage.bash` run the full suite because narrowed selections do not reproduce CI percentages. The helper writes `reports/coverage.json` for the per-file gate. Locally, the per-file gate runs only when `juniper-coverage-gap-map` from `juniper-ci-tools>=0.10.0,<0.12.0` is installed; CI installs the tool and fails the `unit-tests` job if the gate reports gaps.

### Test Files

| File | Purpose |
|------|---------|
| `tests/test_config.py` | WorkerConfig validation and env var loading |
| `tests/test_worker_agent.py` | WebSocket `CascorWorkerAgent` lifecycle and protocol handling |
| `tests/test_ws_connection.py` | WebSocket transport, TLS setup, retry logic |
| `tests/test_task_executor.py` | Training task execution payload handling |
| `tests/test_worker.py` | CandidateTrainingWorker lifecycle and state |
| `tests/test_cli.py` | CLI mode routing, argument parsing, and signal handling |
| `tests/test_run_tests.py` | `util/run_tests.py`, the local test runner; see [Running Tests Locally](#running-tests-locally) |
| `tests/conftest.py` | Shared fixtures |

### Quality Checks

```bash
mypy juniper_cascor_worker --ignore-missing-imports  # Type checking
flake8 juniper_cascor_worker                          # Linting
black --check juniper_cascor_worker                   # Format check
isort --check-only juniper_cascor_worker              # Import order
```

---

**Last Updated:** November 29, 2026
**Version:** 0.1.0
**Maintainer:** Paul Calnon
