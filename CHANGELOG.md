# Changelog

All notable changes to `juniper-cascor-worker` will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **CI runs the tests on the installed wheel, with only `$HOME` writable, on x86-64 and arm64** (PR 4.4 and the worker's
  part of PR 4.5 of juniper-ml's `notes/JUNIPER_2026-12-26_JUNIPER-ECOSYSTEM_LOGGING-IMPLEMENTATION-PLAN.md`; LR-C6, LR-C8).
  `util/test_installed_wheel.bash` installs the wheel in a container with a read-only root and no checkout, and runs the
  suite there. `tests/test_installed_wheel.py` starts the real command and trains a real candidate, and requires each to
  log under `~/.local/state/juniper/`. The Quality Gate needs both legs. No GPU leg: no runner here has a GPU.
  - **`--gpu` runs the same suite on a host's NVIDIA GPU**, by hand (LR-C7), and fails unless a candidate opened a CUDA context there.
    Candidates train on the CPU, but seed CUDA too.
  - Four candidate processes that share one stdout must each write whole records.
- **`scripts/juniper-cascor-worker@.service`, a systemd system unit** (PR 4.3 of juniper-ml's
  `notes/JUNIPER_2026-12-26_JUNIPER-ECOSYSTEM_LOGGING-IMPLEMENTATION-PLAN.md`; LR-04, LR-C4). It appends stdout and stderr
  to `/var/log/juniper/juniper-cascor-worker.log`; the instance is the account it runs as. Create `/var/log/juniper` first, as its header
  shows: systemd opens the file before it creates `LogsDirectory`. `test_systemd_units.py` checks both units with
  `systemd-analyze verify`.

### Changed

- **`scripts/juniper-cascor-worker.service` names its log mode, `JUNIPER_CASCOR_WORKER_LOG_MODE=12factor`**, so its records go to the journal whatever
  juniper-logging would pick. It also sets `JUNIPER_CASCOR_WORKER_LOG_DIR` to the checkout's `logs/`, which its sandbox can write, for
  a `.env` that asks for `custom`, and starts when `logs/` does not exist. Copy the unit again to get this.
  - `JUNIPER_CASCOR_LOG_MODE=12factor` is set too, because the candidates log through juniper-cascor-model, which reads
    that name.
- **Both units' headers say what the worker needs to start**: `JUNIPER_CASCOR_WORKER_SERVER_URL` in `.env`. They called `.env` optional
  and named the deprecated `CASCOR_SERVER_URL`. They also name the environment the units use, `JuniperCascor1`.

## [0.10.0] - 2026-12-30

### Changed

- **The CLI sets logging up through juniper-logging** (PR 3.4 of juniper-ml's logging plan,
  `notes/JUNIPER_2026-12-26_JUNIPER-ECOSYSTEM_LOGGING-IMPLEMENTATION-PLAN.md`; LR-10, LR-15, LR-36, LR-86 of
  `notes/JUNIPER_2026-12-24_JUNIPER-ECOSYSTEM_LOGGING-REQUIREMENTS.md`). It replaces `logging.basicConfig`.
  - **`--log-level` takes the whole level table**, in any case: `TRACE`, `VERBOSE`, `DEBUG`, `INFO`, `STATUS`,
    `AUDIT`, `WARNING`, `ERROR`, `CRITICAL`, `FATAL`. It took four names. Any other value is still an error.
  - **`JUNIPER_CASCOR_WORKER_LOG_LEVEL` and `JUNIPER_LOG_LEVEL` set the level** when the flag is absent; the flag
    outranks both. The worker had no level variable. An unknown value in either stops the worker at startup with exit
    code 2 and names the variable.
  - **Mode, format, console, directory and file resolve the same way**, from `JUNIPER_CASCOR_WORKER_LOG_<PARAM>` and
    `JUNIPER_LOG_<PARAM>`. In 12-factor mode (the default under Kubernetes, in a container, or in a unit whose output
    goes to the journal) every record goes to stdout, one line each, and no file is opened. In custom mode (the
    default elsewhere) the worker also writes `cascor-worker.<pid>.log` under
    `$XDG_STATE_HOME/juniper/cascor-worker/logs`.
  - **BREAKING for anything that reads the worker's output**: records go to **stdout**, where `basicConfig` wrote
    stderr, and the line is juniper-logging's,
    `[file: function:line] (2026-12-30T03:59:59.045Z) [LEVEL] message`, where it was
    `2026-12-30 03:59:59,045 [LEVEL] logger.name: message`. The first record names the mode, format, level, directory
    and file. On a host outside a container or a journal-connected unit the worker now writes a log file.
- **A candidate's level follows every route that sets the worker's level**, a variable as well as `--log-level`, and
  `STATUS` reaches it by name. A level its logger has no name for (`AUDIT`, or a number between two table levels)
  becomes the next level above it, where it became `INFO`: a worker at `AUDIT` no longer gets its candidates' `INFO`
  records.
- **New direct dependency: `juniper-logging>=0.1.1,<0.3.0`** (stdlib-only; already installed through
  juniper-cascor-model).
- **Both locks were regenerated** by the lockfile-update workflow, which runs when `pyproject.toml` changes. They pin
  juniper-logging 0.1.2 and juniper-config-tools 0.1.2 (both were 0.1.1; each is a packaging patch with unchanged
  code), numpy 2.6.0 (was 2.5.5), PyYAML 6.0.5 (was 6.0.4), annotated-types 0.9.0 (was 0.8.0) and filelock 4.7.0 (was
  4.3.2). `requirements.lock` also moves three CUDA pins (cuda-bindings 13.5.1, cuda-pathfinder 1.10.2,
  nvidia-nvjitlink 13.5.79). torch stays at the Dockerfile's `ARG TORCH_VERSION`.

### Removed

- `constants.VALID_LOG_LEVELS`, `constants.LOG_FORMAT` and `constants.CANDIDATE_UNIT_LOG_LEVEL`: the level table and
  the line format are juniper-logging's, and the candidate fallback is the rule above.

## [0.9.0] - 2026-12-29

### Changed

- **The worker floors juniper-cascor-model 0.3.0**, was 0.1.1, and both locks pin it, was 0.2.0. 0.3.0 is phase 2 of
  juniper-ml's logging plan (`notes/JUNIPER_2026-12-26_JUNIPER-ECOSYSTEM_LOGGING-IMPLEMENTATION-PLAN.md`): the
  candidate logs through juniper-logging's level table, and each `CandidateUnit` binds its own logger, so the level
  the worker passes as `CandidateUnit__log_level_name` is the level that unit logs at and no longer moves the class
  level. Its four per-epoch records are DEBUG, every text record carries an ISO 8601 UTC timestamp with milliseconds,
  and an installed copy writes its log file under `$XDG_STATE_HOME` (or stdout only under systemd, Kubernetes or a
  container).
- **New transitive dependency: juniper-logging 0.1.1** (stdlib-only, through juniper-cascor-model). Both locks pin
  it; no other pin moves.
- The floor also means every worker applies `"best"` as well as `"last"` (0.8.0 with model 0.1.1 applied `"last"`
  only).

## [0.8.0] - 2026-12-27

### Added

- **The worker applies juniper-cascor's `candidate_weight_selection` and says so** (juniper-cascor's design note
  `notes/JUNIPER_2026-12-24_JUNIPER-CASCOR_CANDIDATE-OBJECTIVE-AND-OPTIMIZER-METAPARAMETERS-DESIGN.md` §11.6; the
  Overtoad's ruling of 2026-12-26). Without it a server set to keep each candidate's best epoch could not use remote
  workers.
  - A `task_assign`'s `training_params` may carry `candidate_weight_selection`, `"best"` or `"last"`. **A task
    without it is trained as `"last"`**, the behavior a server that does not send it expects. The value is passed to
    `CandidateUnit` explicitly, so the installed juniper-cascor-model's own default never decides it.
  - The `task_result` reports the value applied. A value the installed juniper-cascor-model cannot apply (0.1.x has
    no such argument, so it applies only `"last"`) fails the task with an error and reports none, and the server
    retrains the candidate locally.
  - `register` capabilities gain `candidate_weight_selection`, the values this worker applies. juniper-cascor sends a
    pool to remote workers only when every registered worker lists the pool's value.
  - `"best"` needs juniper-cascor-model 0.2.0 (PyPI 2026-12-27); with 0.1.1 the worker advertises and applies `"last"`
    only, with results bit-identical to 0.7.0's.
- **The worker applies juniper-cascor's candidate patience and convergence threshold** (the same design note, §11.7).
  Until now a remote candidate always trained with juniper-cascor-model's defaults, whatever the server's network
  was set to.
  - A `task_assign`'s `training_params` may carry `candidate_patience` and `candidate_convergence_threshold`; each
    is passed to `CandidateUnit` as `CandidateUnit__patience` / `CandidateUnit__convergence_threshold`. **A task
    without them is trained with the unit's defaults**, which a server that does not send them expects.
  - The `task_result` reports each value applied, under the same key. A control the installed `CandidateUnit` does
    not take fails the task, and the server retrains the candidate locally.
  - `register` capabilities gain `candidate_controls`, the keys this worker applies (both, with every
    juniper-cascor-model it accepts; none when no `CandidateUnit` imports).

### Changed

- **Both locks pin juniper-cascor-model 0.2.0**, was 0.1.1, so the worker image applies `"best"` as well as
  `"last"`. 0.2.0's `requires_dist` equals 0.1.1's, so no other pin moves. `pyproject.toml`'s `>=0.1.1` floor is
  unchanged: a worker on 0.1.1 advertises `"last"` only, and juniper-cascor sends it no `"best"` pool.

## [0.7.0] - 2026-12-25

### Added

- **`util/run_tests.py` runs any subset of the tests locally, with the commands CI runs** (new, with
  `tests/test_run_tests.py`). It is a thin `RepoSpec` over the shared engine, `juniper_ci_tools.run_tests` in
  juniper-ci-tools 0.10.0, and step 5.2 of § 4.3 in juniper-ml's
  `notes/JUNIPER_2026-11-26_JUNIPER-ECOSYSTEM_RUN-TESTS-ENGINE-EXTRACTION-PROPOSAL.md` (the Overtoad ruled option A of
  that proposal on 2026-11-26).
  - Every workflow job that runs pytest is a lane, read from the workflows on every run: `unit-tests` (pytest on
    `tests/` with coverage, then the 80% floor and the per-file gate), `integration-tests` (`-m integration`, exit 5
    passes as in CI), and two that `all` leaves out: `security` (needs the gitleaks binary) and the nightly
    `slow-or-integration-tests`. Reports go to a run directory under the primary checkout's `tmp/`, never into
    `reports/`. `docs/REFERENCE.md` § Running Tests Locally documents it; `AGENTS.md` points at it.
  - The script installs nothing, torch included. CI pins torch to the Dockerfile's `ARG TORCH_VERSION` through a
    shell variable, which the engine cannot evaluate, so the preflight checks only that torch is installed and meets
    the package's `torch>=2.10.0` floor.
  - **The `[test]` extra gains `juniper-ci-tools>=0.10.0,<0.11.0`**: every job that collects `tests/` loads the
    runner. `ci.yml`'s two later installs in jobs that install `.[test]`, the per-file gate step and
    `dependency-docs`, move from `>=0.9.0,<0.10.0` to the same range; the old one would have downgraded the engine to
    0.9.1, and `dependency-docs` would have recorded 0.9.1 in `conf/requirements_ci.txt`. The `docs` job,
    `sequence-safety.yml` and `main-verify.yml` keep `>=0.9.0,<0.10.0`: they install juniper-ci-tools alone, and no
    lane reads their installs. `util/run_coverage.bash`'s install hint and the per-file gate's range in
    `docs/REFERENCE.md` and `docs/DEVELOPER_CHEATSHEET.md` (1.1.6) follow the gate, as #193 kept them.
  - `tests/test_run_tests.py` (19 tests) pins the spec against the real workflows and the docs through the engine's
    public API only, so an engine patch release cannot break it. CI's `unit-tests` job collects it.
- **CI runs the tests on Python 3.15 as well, as informational legs that block nothing.** Phase 1 of the ecosystem's
  Python 3.15 migration (the Overtoad's request of 2026-11-14): 3.15 results are reported, and no merge, commit or
  deployment waits on them.
  - `ci.yml`'s `unit-tests` gains `Unit Tests + Coverage (Python 3.15 on ubuntu-latest)`, an `include` entry with
    `experimental: true`. The job's existing `continue-on-error: ${{ matrix.experimental == true }}` applies to that
    leg alone, so a red 3.15 leg leaves `needs.unit-tests.result`, the Quality Gate and `build` unchanged. The context
    is not in ruleset 14250447. The comment above `continue-on-error` no longer says the macOS leg is in its soak,
    which #40 ended on 2026-05-01.
  - `ci.yml`'s `integration-tests` gains `Integration Tests (Python 3.15)` the same way, with a new job-level
    `continue-on-error: ${{ matrix.experimental == true }}`. The ruleset requires the 3.12, 3.13 and 3.14 contexts,
    whose names are unchanged.
  - `scheduled-tests.yml`'s `Slow / Integration Tests` matrix gains the same informational 3.15 leg. Its job name now
    spells out the `(<version>)` suffix GitHub used to append, so the three existing legs post the same names.
  - The pattern was measured on juniper-data#538 (run 43655144734): with the 3.15 leg failed on purpose, the leg's
    check read `failure`, that repository's Quality Gate printed `Unit Tests: success` and passed, and every job that
    `needs: [unit-tests]` ran.
  - Unchanged on purpose: `pre-commit` (3.12-3.14; the Overtoad ruled out a 3.15 pre-commit in phase 1),
    `requires-python`, the classifiers, the black, mypy and ruff targets, and the Docker base.
  - `AGENTS.md` (§ CI/CD) and `docs/DEVELOPER_CHEATSHEET.md` (1.1.2) describe the legs.
- **The publish path asserts that the image serves, and that it is the version it is tagged**
  (`util/check_image_serves.py`, new; `publish-image.yml`). The existing checks cover what the image
  contains and that the application imports. 0.5.0 and 0.6.0 each shipped a package whose
  `__version__` read `0.4.0`, and every one of those checks passed. The new script starts the image
  as deployed, with its own entrypoint and command. It requires the health server to answer
  `/v1/health` with 200 on 127.0.0.1:8210 inside the container. It also requires one version across
  the installed metadata, `__version__` and the health body, and on a release that version is the
  one in the **tag**. An absent `__version__` fails: the class-2 sweep once scored that shape as a
  pass. The check runs on the PR arm against the image just built, and on the publish path against
  each pushed digest before the digest is exported. So a failing arch never reaches the merge job,
  and no tag is written. The same script also goes into the four other image repos. Against the
  published images it passes worker 0.6.1, fails `juniper-cascor:0.11.0` on the stale
  `meta.version` its envelope reports, and fails `juniper-data:0.15.0` when told to expect 0.16.0.
  `tests/test_check_image_serves.py` (new, 24 tests) needs no Docker. Two mutations each fail it:
  an absent version scored as a pass, and a release compared against `pyproject.toml` instead of
  its tag. This is item 5 of the juniper-ml container-registry rollout handoff.

### Changed

- **Both locks pin `juniper-cascor-model` 0.1.1, was 0.1.0** (juniper-cascor#814). `requirements.lock`, and
  `requirements-cpu.lock`, which the image installs, move that one pin and nothing else. 0.1.1's candidate logger obeys
  the level its host sets: in 0.1.0 a `CandidateUnit` printed four INFO lines per epoch whatever
  `CandidateUnit__log_level_name` or `Logger.set_level` said, at 2 to 10 ms a line. An installed copy now logs to
  `$XDG_STATE_HOME/juniper/juniper-cascor/logs` instead of inside the environment, and a log file it cannot write is
  reported once on stderr. With the next entry, the worker's candidates follow its own log level. `pyproject.toml`'s floor
  rises from `>=0.1.0` to `>=0.1.1` in 0.7.0, so `pip install -U juniper-cascor-worker` moves an environment off 0.1.0;
  under 0.1.0 the next entry's fix does nothing.

- **A candidate logs at the worker's own level, not a hard-coded INFO** (juniper-cascor#814; requirements LR-36 and LR-86
  in juniper-ml's `notes/JUNIPER_2026-12-24_JUNIPER-ECOSYSTEM_LOGGING-REQUIREMENTS.md`). `execute_training_task` passes
  the effective level of its logger, which `--log-level` sets, as `CandidateUnit__log_level_name`, so
  `--log-level WARNING` silences the four INFO lines a candidate prints per epoch. The default, INFO, behaves as before.
  A level cascor's logger cannot name falls back to `CANDIDATE_UNIT_LOG_LEVEL` (INFO). It needs juniper-cascor-model
  0.1.1, which the locks pin; under 0.1.0 the candidate ignores the level. Measured against the 0.1.1 wheel: a 20-epoch
  candidate printed 84 INFO lines at INFO and none at WARNING. The legacy `--legacy` path runs cascor's own worker loop
  and is unchanged.

- **The run_tests engine pin admits juniper-ci-tools 0.11.x: `juniper-ci-tools>=0.10.0,<0.12.0`** (was `<0.11.0`), in
  the `[test]` extra, `util/run_tests.py`'s `ENGINE_REQUIREMENT`, `ci.yml`'s two later installs,
  `util/run_coverage.bash`, `docs/REFERENCE.md` and `docs/DEVELOPER_CHEATSHEET.md` (the runner suite holds every
  stated range equal to the per-file gate's install). Pin policy B, which the Overtoad ruled on 2026-11-30 (§ 9.4 of
  juniper-ml's `notes/JUNIPER_2026-11-29_JUNIPER-ECOSYSTEM_RUN-TESTS-ENGINE-0-11-0-DESIGN.md`): a repo already on the
  shared engine widens its ceiling before engine 0.11.0's Release, so one environment can hold the 0.11.x engine that
  juniper-canopy and juniper-deploy will adopt without this repo's runner suite failing its installed-engine range
  check. The floor stays at 0.10.0; it rises only in the pull request whose spec first uses a 0.11.0 field.
- **torch 2.14.0 → 2.15.0: the Dockerfile's `ARG TORCH_VERSION` and the recipe in `requirements-cpu.lock`'s
  header (Overtoad ruling 2026-11-29).** `lockfile-update.yml` regenerates `requirements.lock` with torch unpinned
  and `--upgrade`. So the regeneration this change's `pyproject.toml` edit set off resolved PyPI's newest torch,
  2.15.0, and its CUDA stack: `cuda-toolkit` 13.2.2 without `curand`, `nvidia-cudnn-cu13` 9.26.0.51,
  `nvidia-nvshmem-cu13` 3.7.2 and `triton` 3.9.0, exactly what torch 2.15.0 requires on Linux. The workflow derives
  `requirements-cpu.lock` from the Dockerfile's pin, though, and 2.14.0 needs `cuda-toolkit` 13.0.3 with `curand`,
  as `main`'s lock had.
  - The GPU lock, the image and CI's unit tests, which install `torch==${TORCH_VERSION}+cpu`, now name one torch.
  - The PyTorch CPU index serves `torch==2.15.0+cpu` for CPython 3.12 to 3.15 on x86_64 and aarch64, which covers
    both image architectures and every CI leg. PyPI serves the macOS arm64 wheels the macOS leg installs.
  - Run locally with uv 0.11.8, the bot's version, the regeneration recipe with the new override reproduces both
    locks' pins exactly.
  - `pyproject.toml`'s pytest `filterwarnings` ignores one torch 2.15 `UserWarning`: `Skipping device ... that does
    not support Metal`, which it emits once per process. On `macos-latest`, whose VM GPU is the "Apple Paravirtual
    device", it fired while a `CandidateUnit` trained, and `error` turned it into a failed task in
    `tests/test_cw05_wave1_candidate_execution.py`. 2.14 did not emit it, and Linux and the image have no Metal
    device. Every other warning is still an error.
  - `lockfile-update.yml` resolved the GPU lock against an unpinned torch, so the next torch release could open the
    same gap. Fixed: the bot and the Lockfile Freshness gate now hold torch at `ARG TORCH_VERSION` (under Fixed).
- **`agents-md-touch-up.yml` pins `actions/checkout` to a commit SHA (Overtoad ruling 2026-11-03).** It checked out with
  the `v7.0.1` tag, the only tag-only `actions/checkout` in `.github/workflows/`. It now uses
  `3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1`, the commit that tag resolves to and the pin every other
  workflow here uses, so behaviour is unchanged. A census of the nine Juniper repositories' `main` on 2026-11-01 found
  249 `actions/checkout` uses, 242 pinned to that SHA; the seven tag-only ones were this workflow's copies, one per
  repository. juniper-data#503 pinned juniper-data's, and this change is one of the seven that pin the rest.
- **A failed Bandit SARIF upload now fails `Security Scans` on a pull request (Overtoad ruling 2026-10-30).**
  `.github/workflows/ci.yml`'s upload step is `continue-on-error: ${{ github.event_name != 'pull_request' }}`, as in
  juniper-cascor#735. The required `Bandit` check is created by code scanning from that upload, so before this a
  failed upload left the PR waiting for a context that never posted while `Security Scans` stayed green. Now the PR
  shows the failure, with the cause in the step log. Every other event still tolerates it. Found in the 2026-10-08
  flood-3 disposition (juniper-ml `notes/JUNIPER_2026-10-08_JUNIPER-ECOSYSTEM_CURSOR-FLOOD-3-DISPOSITION.md` §8).
- **Temporary files go in the repo's gitignored `tmp/`, never `/tmp` (Overtoad directive, 2026-10-26), and the
  Overtoad's rulings on it are applied.** `/tmp/` is ignored, the CPU-lock recipe uses `tmp/`, and `AGENTS.md`
  § Temporary files carries the rule and the rulings, retention included. `juniper-check-doc-links` passes
  `--exclude tmp` in the pre-commit hook, in CI and in the `AGENTS.md` command, and `.dockerignore` lists `tmp/`
  (beside the `*.tmp` file suffix); nothing keeps pytest out of it, and counting scripts are to choose their
  scope as to `tmp/` deliberately (the Overtoad's revised ruling). To stay under the memory budget, `AGENTS.md`'s
  Key Files table moved verbatim to `docs/REFERENCE.md`.

### Fixed

- **The WebSocket worker honors `JUNIPER_CASCOR_WORKER_HEALTH_PORT` and `JUNIPER_CASCOR_WORKER_HEALTH_BIND`**
  (#251). `cli.py`'s `_run_websocket` built its `WorkerConfig` without either, so the health server always took
  `127.0.0.1:8210`: a second worker on one host or network namespace exited at startup with `address already in use`,
  and a port set in the environment was ignored without an error. It now resolves both as `WorkerConfig.from_env`
  does, legacy `CASCOR_WORKER_HEALTH_*` names and `_FILE` indirection included. One worker per container was
  unaffected. `tests/test_cli.py` pins the defaults, the canonical and legacy names, and the canonical name winning.
- **`requirements.lock` follows the torch the image ships: the lockfile bot resolves it, and the Lockfile Freshness
  gate checks it, at the Dockerfile's `ARG TORCH_VERSION`.** `lockfile-update.yml` regenerated the GPU lock with torch
  unpinned and `--upgrade`, so the lock took the CUDA stack of PyPI's newest torch, while `requirements-cpu.lock`, the
  image and CI's unit tests follow the Dockerfile's pin. `ci.yml`'s required Lockfile Freshness gate resolved torch
  unpinned as well, and the lock-parity test compares only the pins outside the CUDA stack, so nothing went red.
  #239's `pyproject.toml` edit set the bot off after torch 2.15.0 shipped: the lock gained 2.15.0's stack
  (`cuda-toolkit` 13.2.2, no `nvidia-curand`) under a Dockerfile pinning 2.14.0 (13.0.3, with curand), and the
  Overtoad ruled the torch bump that made them agree.
  - Both steps read `ARG TORCH_VERSION` out of the Dockerfile, refuse when it is absent, and write
    `torch==${TORCH_VERSION}` to `tmp/torch-constraint`, which `uv pip compile` takes as `--constraint`. The path is
    repo-relative because uv writes the bot's command into the lock's header; `tmp/` is gitignored, and the bot
    commits the two locks only.
  - The gate now fails a lock resolved for another torch: its CUDA pins contradict the constraint, so uv finds no
    solution, or the pins differ. Its error gives the constrained recipe; the old hint's command reproduced the defect.
    Measured with uv 0.11.8 against `main`'s lock: the gate passes with the Dockerfile at 2.15.0 and fails at 2.14.0
    (`No solution found`), while the old form passed both.
  - `requirements.lock` is regenerated with the new recipe. Only its header line changes: the pins are identical, at
    2.15.0, with `--upgrade`.
  - `tests/test_cuda_lock_follows_dockerfile_torch.py` (7 tests) runs each step's own `run:` block against a stand-in
    `uv` and a Dockerfile naming torch 9.8.7: the constraint the bot and the gate pass, the gate's three outcomes,
    both refusals, and the lock's header. juniper-ml's
    `util/ad-hoc/2026-11-29_cascor_worker_lock_bot_mutation_check.py` measured it: the control passes, and all 12
    mutants are killed, among them `main`'s copy of each of the three files.
  - Unchanged: the bot still runs only on a `pyproject.toml` change or a Dependabot push. A pull request that bumps
    `ARG TORCH_VERSION` alone now fails the gate whenever the new torch's dependencies differ from the lock's, until
    both locks are regenerated with the recipes in their headers.

- **The nightly `scheduled-tests.yml` lane runs again under pytest 9.2.0: it selects `-m integration`.** The workflow
  came from juniper-ml's `notes/templates/ci/scheduled-tests.yml` and kept the template's default selector,
  `-m "slow or integration"`, although the template's TODO 2 says a repo without `slow` markers should use just
  `integration`. This repo registers no `slow` marker and runs pytest with `--strict-markers`. From pytest 9.2.0 an
  unregistered marker in a `-m` expression is a usage error under `--strict-markers`, so every leg exited 4
  (`ERROR: Unknown marker(s) in '-m' expression: slow`) on every nightly run from 2026-10-28, the first to install
  9.2.0, through 2026-11-15. pytest 9.1.1 had accepted the same expression (both measured on 2026-11-15 against a
  two-test project).
  - The selector is now `integration`. It selects what the old one did, since `--strict-markers` already refused any
    test marked `slow`.
  - A comment on the step says why. Each leg runs the integration tests the lane ran before the break (the last clean
    run, on 2026-10-26: `5 passed, 511 deselected`).

- **A failing informational Python 3.15 leg no longer shows as a failed check** (the Overtoad's report of 2026-11-15:
  the 3.15 tests "are supposed to produce an informational message without affecting the ability of code to commit,
  push, PR, or merge"). The job-level `continue-on-error` that came with the legs keeps the Quality Gate's
  `needs.<job>.result` green, but on its own a failing leg's check still concludes `failure`: the pull request shows
  a red X and "Some checks were not successful", its merge state reads `UNSTABLE`, and `gh pr checks` and any tool
  that reads every check call it failing. `ci.yml`'s two 3.15 legs pass on `main` today, so none shows red yet; the
  first 3.15 failure would have.
  - Every step of `ci.yml`'s `unit-tests` and `integration-tests` and of `scheduled-tests.yml`'s
    `slow-or-integration-tests` now carries an `id` and `continue-on-error: ${{ matrix.experimental == true }}`, so
    on the 3.15 leg a failing step neither stops the job nor turns its check red. A last step, `Report the
    informational Python 3.15 result` (`if: always() && matrix.experimental == true`), reports each failed step as a
    `::warning` annotation and as a table in the job summary, and emits a `::notice` when every step passed. The
    blocking legs are unchanged: the expression is false on them.
  - Measured on juniper-ml#2578 (head `91591864`): its `Regression Tests (Python 3.15)` check concluded `success`
    while two of its steps failed, and carried the warning annotation naming them.
  - Applied by juniper-ml's `util/ad-hoc/2026-11-15_py315_informational_green_legs.py` (juniper-ml#2578), a textual
    edit checked by re-parsing the workflow: the same steps in the same order plus the report step, and no other job
    changed. `tests/test_dockerfile_cpu_torch_pin.py` still finds `unit-tests`' `Install dependencies` step by name.

- **`lockfile-update.yml` regenerated the locks on release-proposal PRs.** Its `pull_request`
  arm fires on any `pyproject.toml` change, and a release proposal's version bump is one, so the
  `--upgrade` regen ran on `release/**` branches and committed whatever upstream had moved. The
  job now skips a head branch that starts with `release/`, the clause juniper-data,
  juniper-cascor and juniper-canopy have carried since juniper-ml#1099. A version bump cannot
  change dependency resolution, and the required Lockfile Freshness gate is constraint-mode, so it
  stays green on such a PR. **0.6.1 shipped an unannounced lock refresh this way**: the 0.6.1
  proposal (#194) picked up `bca33c99`, which moved `filelock` 3.32.6 → 4.0.1, `fsspec`
  2026.7.0 → 2026.9.0 and `networkx` 3.6.1 → 3.7 in the CPU image lock. Neither the `[0.6.1]`
  notes nor the Release body mention it. An import check of the published 0.6.1 amd64 image
  passed for all three and for `juniper_cascor_worker.worker`.
- **`AGENTS.md` called `Sequence Safety` advisory and said neither sequence-safety workflow
  is a required status check.** Ruleset `juniper-cascor-worker-rules` (14250447) requires
  that context on `main`, so a red run blocks the merge. The section is now titled
  *(Required)*. It says the check sits outside `ci.yml`'s Quality Gate `needs:`, so a green
  Quality Gate does not mean mergeable, and it gives the ruleset query. It also says an Overtoad
  label greens the check for one PR, while `main-verify.yml` runs after the merge and is
  cleared only by the commit trailers. The same claim is corrected in the `docs/REFERENCE.md`
  tree, in `main-verify.yml`'s header, and in `sequence-safety.yml`'s concurrency comment.
  Comment text only in the workflows; the parsed YAML is unchanged.
- **`lockfile-update.yml` could commit an empty lockfile, or empty one lock of the pair.** The
  commit step built its `createCommitOnBranch` payload with
  `--arg contents "$(base64 -w0 requirements.lock)"` and
  `--arg cpu_contents "$(base64 -w0 requirements-cpu.lock)"`. A failure inside a command
  substitution used as a command argument does not trip `set -e`, so a failing or silent `base64`
  handed jq an empty string and the step went on to commit it. A failure on one file alone would
  have committed the other lock regenerated and this one empty, splitting the derived pair. Both
  files are now encoded on their own lines, where `set -e` does stop the step, and an empty payload
  for either is refused (`::error::base64 produced an empty payload -- lockfiles NOT committed`)
  before gh is called. **Latent**: the step runs on `ubuntu-latest`, whose GNU `base64` does not
  fail this way. Found by the flood-3 evaluation (juniper-ml
  `notes/JUNIPER_2026-10-08_JUNIPER-ECOSYSTEM_CURSOR-FLOOD-3-DISPOSITION.md` §4).
- **The lockfile regen's own failure message never printed: a GraphQL error ended the step at the
  `gh` line** (`lockfile-update.yml`, banner 0.1.1). `gh api graphql` exits 1, not 0, on a response
  that carries GraphQL `errors` (it writes the body to stdout and `gh: <message>` to stderr; cli/cli
  `pkg/cmd/api/api.go`, `processResponse`), and on an HTTP failure. Called bare under
  `set -euo pipefail`, that exit ended the commit step before its `.errors` check, so
  `createCommitOnBranch failed — lockfiles NOT committed:` was unreachable and a failing run would have logged
  only gh's line. The step now captures gh's exit status and stderr, prints gh's message with the
  `CROSS_REPO_DISPATCH_TOKEN` value masked, and fails with its own diagnostic: the GraphQL `errors`,
  gh's exit status and what to do, or, when the response carries no `errors`, `gh api graphql failed`
  and the branch to check, because that log cannot show whether the commit of the lock pair landed.
  A successful run prints what it printed before. The new `tests/test_lockfile_commit_gh_failure.py`
  runs the step's own shell against a stub gh that fails as the real CLI does (the body on stdout,
  then its message on stderr, then the exit status): eight cases pin both diagnostics, the mask and
  gh's exit status, and all eight fail against the old step; a ninth pins a successful run's exact
  output and its one request carrying both locks. A port of juniper-canopy#814, under the Overtoad's
  ruling 26 (2026-11-12) of the Cursor flood-4 evaluation.
- **Two workflow headers described behaviour their workflows do not have.** `main-verify.yml`
  said the catch-up base is the most recent SUCCESSFUL run. Since #171 the resolver takes the
  newest of the last 20 completed runs whose `Assert screens reached a verdict` step passed, so a
  run with a finding advances the base, and it falls back to the last successful run only after
  that. Four more comments in the file repeated the old claim (the `actions: read` notes in the
  header and on the job, and the base comments in the resolver and screens steps) and now match.
  `claude.yml` said `ANTHROPIC_API_KEY` is set at the org level. This repo is user-owned, so no
  organization secret reaches it; the key is a repository secret (added 2026-10-08), and
  `docs/DEVELOPER_CHEATSHEET.md`'s sentence quoting the old header now quotes the new one. Comment
  text only: `claude.yml` parses identically, and `main-verify.yml` differs only in shell comment
  lines inside its `run:` blocks. Both are flood-3 §4 rows; §4 had left this repo's resolver
  unchecked, and it implements the screened tier.
- **Gitleaks scans a pull request's whole `base..head`, merge commits included** (the port of juniper-data#530 under
  ruling 10 in section 8 of juniper-ml's `notes/JUNIPER_2026-11-06_JUNIPER-ECOSYSTEM_CURSOR-FLOOD-4-DISPOSITION.md`).
  On `pull_request`, `gitleaks/gitleaks-action` at `e0c47f4f` (v3.0.0) lists the pull request's commits with one
  unpaginated request (30 per page) and scans `--no-merges --first-parent <first>^..<last>` across that page, so
  commit 31 onwards is never scanned, a commit a merge brought into the branch is dropped, and no merge commit's own
  changes are scanned. The first two are latent here: of the 227 pull requests before this change (#1 to #229, read
  on 2026-11-15) the largest has 8 commits, and every one of the 25 merge commits merges `main` into its pull request.
  The third gap is real: no pull-request scan here saw what those merge commits changed themselves (#217, six
  commits, three of them merges of `main`, logged `3 commits scanned.`).
  - `ci.yml`'s `security` job (`Security Scans`, a required check; its name, `needs`, `permissions` and checkout are
    unchanged): the action skips `pull_request` and sets `GITLEAKS_VERSION: "8.24.3"`, the version it already
    resolved to, so a bump of the action SHA cannot split the engine between events; `push` and `workflow_dispatch`
    still run it. Two new steps, juniper-data's shell unchanged, install the same 8.24.3 checked against the
    release's SHA-256 and scan every commit of the event's `base..head` with `--remerge-diff`, behind a `git` filter
    that deletes git's `remerge` notes, refusing octopus merges and SHAs the checkout does not hold. The action
    step's comments described v2.3.9 and now describe v3.0.0; `FORCE_JAVASCRIPT_ACTIONS_TO_NODE24` stays.
  - On a pull request the report is `gitleaks.sarif` in the existing `security-reports` artifact. The action's own
    `gitleaks-results.sarif` artifact is still uploaded on `push` and `workflow_dispatch`, and no longer on a pull
    request.
  - `tests/test_gitleaks_pr_scan.py` (new, 26 cases: juniper-data-client#260's file and one case of this
    repository's): seven static cases pin the wiring, a leak failing the required check included; eleven run the scan
    step's own shell with a stand-in engine; eight run it with the real engine. The unit lane's `pytest tests/`
    collects it on every leg, where the real-engine cases skip. After pip-audit, two new steps install the package
    with its `test` extra (`tests/conftest.py` imports it, and the job installed no pytest) and run the file with
    `GITLEAKS_PARITY_REQUIRED=1` on every event. `util/ad-hoc/2026-11-14_verify_gitleaks_pr_scan_tests_are_not_vacuous.py`
    is its mutation check; CI does not call it.
  - `docs/DEVELOPER_CHEATSHEET.md` (1.1.3) gains § Secret scan (Gitleaks). `AGENTS.md` no longer says the weekly
    `security-scan.yml` runs Gitleaks, at 08:00: it runs Bandit and pip-audit, on Mondays at 06:00 UTC.
- **PyPI now receives the files TestPyPI took: `publish.yml` builds once, and the run checks every upload by sha256
  against TestPyPI** (the Overtoad's directive of 2026-11-15: "deploy to pypi should send the same artifact that was
  already sent to testpypi. an identical hash check, of the artifacts after testpypi deploy and prior to pypi deploy,
  might also be helpful here to prevent this from slipping through the cracks again."). `publish.yml` ran
  `python -m build` in its TestPyPI job and again in its PyPI job, so PyPI served a second build of every release:
  0.6.1's wheel is `1b5b7fc0…` on PyPI and `c4bfce97…` on TestPyPI, and its sdist `c69d9439…` against `b2d2a3cb…`;
  0.6.0's files differ the same way. This ports juniper-cascor's fix (juniper-cascor#763, #767), template verbatim.
  - **Build once.** A new `build` job, `Build and Validate`, runs the same commands once (`pip install build twine`,
    `python -m build`, `twine check dist/*`, Python 3.12), records the files' sha256 in `SHA256SUMS` and uploads
    `dist/` and `SHA256SUMS` as one artifact, `juniper-cascor-worker-dist`, kept 90 days so it outlives the `pypi`
    gate (at most 30 days) and the 30-day re-run window. On a re-run attempt its first step,
    `Reuse an earlier attempt's artifact`, finds that artifact and skips the rest of the job. It carries the guard
    `startsWith(github.event.release.tag_name, 'v')`; every release of this repository is tagged `v<version>`.
  - **TestPyPI.** `Publish to TestPyPI` downloads the artifact, checks it against `SHA256SUMS`, uploads it, and
    requires TestPyPI's JSON for the version to list exactly those files with those sha256 (polled up to 20 times,
    15 s apart, for CDN lag; another sha256 fails at once). Its checkout, setup-python and install check stay; the
    install check now quotes its requirement, which clears actionlint's SC2086 (info) there.
  - **PyPI.** `Publish to PyPI` keeps its `pypi` environment and gate, no longer checks out or builds anything, and
    uploads the same artifact after checking it against `SHA256SUMS` and TestPyPI's JSON again; PyPI's JSON is
    checked after the upload.
  - **Only the jobs that upload hold `id-token: write`.** The workflow's `permissions` is `{}`: `Build and Validate`
    gets `contents: read` and `actions: read`, `Publish to TestPyPI` `contents: read` and `id-token: write`, and
    `Publish to PyPI` `id-token: write`.
  - **Recovery, in the Overtoad's order (ruling of 2026-11-15).** A `workflow_dispatch` from the release tag with
    `republish_from_testpypi` runs only `Republish the tested files (dispatch only)`, behind the same `pypi` gate: it
    copies TestPyPI's files for the version to PyPI, each checked against TestPyPI's JSON and, while it exists, the
    release run's `SHA256SUMS`, and builds nothing. It copies those files whatever the release run concluded, so it
    applies only when that run's TestPyPI job succeeded or failed on index lag alone, and only tags after v0.6.1
    carry it. If that fails, within 30 days of the release run use "Re-run failed jobs" on it; otherwise cut a new
    patch version, which is also the only fix for a broken package (a TestPyPI job that failed after its upload for
    a real reason). Never "Re-run all jobs". `AGENTS.md` § Publishing states it briefly;
    `docs/DEVELOPER_CHEATSHEET.md` § Publishing and Recovery carries the ladder and the dispatch command.
    `publish-image.yml` is unchanged.
  - Pinned by the new `tests/test_publish_one_artifact.py` (69 cases), ported from juniper-cascor's: the wiring,
    what this workflow kept, each job's exact step list, no `continue-on-error`, the install check's script and the
    uploads' inputs exactly, every template block and the republish job byte-identical to juniper-cascor's, and
    rehearsals that run each template step's own Python against a stand-in index and GitHub API on 127.0.0.1.
- **The republish job copies nothing a release run did not pass, and the install check can mint no credential**
  (rulings 1 and 2 of 2026-11-16; the port of juniper-cascor#777, the one-artifact template's sweep, to the entry
  above, template verbatim).
  - **The install check has a job of its own** (ruling 2). `Verify the TestPyPI install` needs `Publish to TestPyPI`,
    and `Publish to PyPI` needs both. It installs the package TestPyPI serves, so it holds `contents: read` alone: no
    environment and no `id-token`. Until now the check ran in the TestPyPI job, so pip and the check ran with that
    job's OIDC token-request variables in their environment (the check read only the package's metadata). It keeps
    its `setup-python` (3.12), its `--no-deps` install from TestPyPI alone and its metadata check, now run from
    `$RUNNER_TEMP`; it reads the release's tag through the step's `env`, never pasted into the script by an
    expression, and it checks nothing out. `Publish to TestPyPI` drops its checkout and `setup-python` and holds
    `id-token: write` alone, so the job that can mint runs only the template steps and the upload. The new job's name
    holds "TestPyPI", so juniper-ml's release-train ceremony reads its failure as `HALT_TESTPYPI`.
  - **The install retries, then names index lag.** After its 30 s wait it makes the template's 5 tries, 10 s apart,
    and after the fifth failed install fails with "… is not installable from TestPyPI after 5 tries (index lag?):
    Re-run failed jobs; a real failure repeats".
  - **The check finds the package, not only its metadata** (R4-5 of the sweep's review). `importlib.util.find_spec`
    locates `juniper_cascor_worker` without running it (an import needs the package's runtime dependencies,
    `juniper-config-tools` and `numpy` among them, absent under `--no-deps`), and the check fails unless it is found
    with an origin, through `SystemExit`, which `PYTHONOPTIMIZE` keeps where it would strip an `assert`. It prints
    juniper-cascor's neutral line (`TestPyPI install <version> package at <origin>`), with no "OK" before the check
    has passed. A wheel that held the metadata alone passed before.
  - **The republish job refuses unless the tag's release run passed its TestPyPI jobs** (ruling 1).
    `Find the release run's artifact` takes the tag's newest release run, whether or not its artifact has expired, and
    refuses unless `Publish to TestPyPI` and `Verify the TestPyPI install` concluded success in their latest attempt
    (`GET actions/runs/{id}/jobs?filter=all`, each job's record with the highest attempt); it refuses as well when the
    tag has no release run. Until now it copied TestPyPI's files whatever the release run's jobs concluded.
  - **`PUBLISH_TAG_PREFIX: v`**, the template's third parameter: the republish job takes the version from a tag only
    after it, so a `juniper-cascor-worker-v<version>` tag is refused before any request. The build guard repeats the
    prefix, since a job-level `if:` cannot read `env`, and its comment notes that a future `rc*` or `hf*` tag
    convention must widen it.
  - **Comments**, from the template: the republish job's no longer says the ceremony never reads a dispatch run (since
    juniper-ml#2592 its monitor does), and the PyPI job's says TestPyPI's record witnesses the files the run built,
    whose wheel the install check installed.
  - **Docs.** `AGENTS.md` § Publishing and `docs/DEVELOPER_CHEATSHEET.md` (1.1.5) § Publishing and Recovery
    state the install job and the republish job's gate, and the ladder's new facts: when rung 1 refuses; that a
    TestPyPI job which failed on index lag is re-run ("Re-run failed jobs" uploads the same bytes, which the index
    accepts) while a real install-check failure needs a new patch version; that a Release deleted and published again
    leaves rung 1 refusing the tag; that a failed `Verify PyPI serves exactly these files` comes after the upload, and
    needs a new patch version when PyPI lists files this run did not build, but "Re-run failed jobs" on the run whose
    check gave up waiting for the index (the release run, or the republish's dispatch run); and which tags the ladder
    covers.
  - **Pins**, in `tests/test_publish_one_artifact.py` (121 cases, 69 before): the new job's name, `needs`,
    permissions and lack of an environment; the PyPI job needing both TestPyPI jobs; each job's keys, runner and exact
    steps; no `continue-on-error` and no `if:` beyond the listed ones; no `PIP_*` variable in any `env`; each build
    step's command; the install step's exact script and commands, run from `$RUNNER_TEMP`; no `skip_existing` and no
    `attestations: false`; retention of exactly 90 days; the workflow's name ending in "to PyPI"; and the prefix with
    its guard. The template blocks and the republish job are pinned by the sha256 of each with every `uses:` line
    reduced to its action's name (SWEEP item 23), so a Dependabot bump of an action needs no re-port, and a new case
    pins each action to one ref. The rehearsals run the new find step against the stand-in GitHub API (no release run,
    a failed upload, a failed or unfinished install check, a failed build, a job a re-run carried over, with and without
    GitHub's copies, a failure a re-run repaired, a "Re-run all jobs" whose second attempt failed, each listing order, a
    listing over two pages, an older run that passed behind a newer one that failed, and both prefixes), the fetch step
    against a release run and a TestPyPI that name different files, the install step's own shell against stand-in
    `pip`, `python` and `sleep`, and its package check against a real interpreter, `PYTHONOPTIMIZE` set or not. Each of
    59 edits to a copy of the workflow, one at a time, fails the tests.

### Security

- **`.env.example` no longer ships a guessable `CASCOR_AUTHKEY`.** It set `juniper`, a value
  anyone who reads this public repo knows. The legacy mode's multiprocessing manager checks this
  key before it exchanges pickles, so a manager configured with the sample value accepts pickles
  from anyone who can reach its port. Nothing needed the value. The worker has no default, and
  legacy mode refuses to start without a key. How cascor stores and restores its own manager key is
  cascor's concern, tracked in juniper-cascor#691. At current cascor that key is latent, because
  nothing starts a manager. The line is now empty, with a comment on generating a key, and
  `docs/DEVELOPER_CHEATSHEET.md` no longer describes the sample. The image is unchanged, because
  its Dockerfile copies neither file.

## [0.6.1] - 2026-09-22

### Fixed

- **`juniper_cascor_worker.__version__` read `0.4.0` while the package shipped `0.6.0`** (#192).
  The literal in `__init__.py` was never bumped, so **both 0.5.0 and 0.6.0** shipped a package
  that misreports its own version, and `__version__` is in `__all__`. It is now read from installed
  metadata (`importlib.metadata.version("juniper-cascor-worker")`); the literal is only a fallback
  for a source checkout. That matches `juniper_data` and `juniper_canopy`, and stops the drift
  coming back at the next version bump, which a new literal would not. **0.6.1 is the first
  release that ships this fix.** The published 0.6.0 artifacts still report `0.4.0`: the 0.6.0
  wheel's `__init__.py` hard-codes `__version__ = "0.4.0"`, and inside
  `ghcr.io/pcalnon/juniper-cascor-worker:0.6.0`, `__version__` and
  `importlib.metadata.version()` print `0.4.0 0.6.0`. The defect was found by running the
  published image. Reading `pyproject.toml` alone would not have shown it.
- **`.dockerignore` carried no credential exclusions, and the publish path never checked that
  the application imports** (#191). Docker does not honour `.gitignore`. `COPY <pkg>/ ./<pkg>/`
  allowlists a directory, not individual files, so it ships everything beneath it. The new block
  excludes `secrets/`, `*.key`, `*.pem`, `.env` and `.env.*` in both root-anchored and `**/`
  form, plus `*.p12` and `*.pfx` at the root only, and re-includes `!.env.example`. A nested
  `*.p12` or `*.pfx` is not excluded. The image scan looks for both names under `/app` and in
  every installed `juniper*` package, so one that reached the image would fail the publish
  instead of shipping. `publish-image.yml` now runs
  `util/check_image_no_secrets.py` inside both the smoke-built image and the pushed image, and
  imports `juniper_cascor_worker` from the pushed image. Before this, the release path checked the
  torch build and never checked that the application loads. **Nothing leaked.** The excluded paths
  were untracked, so `actions/checkout` never put them in the build context.
- **Eight lines in five files stated `juniper-ci-tools` ranges that CI no longer installs**
  (#193). CI installs `>=0.9.0,<0.10.0` everywhere: `ci.yml`, `sequence-safety.yml` and
  `main-verify.yml`, since #181 and #183. Meanwhile `docs/REFERENCE.md` and
  `docs/DEVELOPER_CHEATSHEET.md` still said `>=0.6.0,<0.7.0`, two lines each.
  `util/run_coverage.bash` gave that range in its comment and in the install hint it prints, so a
  developer who followed the hint got an older `juniper-ci-tools` than CI's per-file coverage gate
  runs. The header comments of `sequence-safety.yml` and `main-verify.yml` described
  `>=0.8.0,<0.9.0`.

## [0.6.0] - 2026-09-11

### Fixed

- **`lockfile-update.yml` regenerated only `requirements.lock`, and committed it UNSIGNED.** Two
  defects in one step. (1) The CPU lock is *derived* from the GPU lock (`--constraint`), so
  regenerating one alone drifts the other -- which is exactly how the two came to differ on 10 of
  their 19 shared pins (fixed in the entry below). The workflow now re-derives
  `requirements-cpu.lock` immediately after the GPU regen, reading the torch pin from the
  `Dockerfile`'s `ARG TORCH_VERSION` and **refusing** if the lock header's recipe disagrees with it,
  preserving the hand-written header uv would otherwise overwrite (and refusing if that header is
  missing rather than silently losing the recipe). Both locks land in **one** commit, so the derived
  pair can never be half-updated. (2) The commit was made by a plain `git commit` + `git push`. The
  `required_signatures` ruleset is `~DEFAULT_BRANCH`-scoped, so that push to `dependabot/pip/**`
  *succeeded* -- and left an unsigned commit in the branch's history, which blocks the very merge the
  push exists to enable. It now goes through `createCommitOnBranch`, which GitHub signs, matching
  juniper-data / juniper-canopy / juniper-cascor. Follow-up 6c of juniper-ml
  `prompts/thread-handoff_automated-prompts/HANDOFF_2026-09-08_container-registry-rollout-wave-2-opened-and-the-cuda-class-in-three-shapes.md`.
- **`requirements-cpu.lock` had drifted from `requirements.lock` on 10 of their 19 shared pins,
  and the unit suite tested a torch the image does not ship.** Two halves of one problem: the CPU
  lock was an *independent* resolution (no `--constraint`), and `lockfile-update.yml` regenerates
  `requirements.lock` alone, so every dependency bump moved one lock and not the other --
  `setuptools` 70.2.0 vs 83.0.0, `numpy` 2.4.4 vs 2.5.1, `websockets` 16.0 vs 16.1.1, `filelock`,
  `fsspec`, `pydantic`, `pydantic-core`, `annotated-types`, `typing-extensions`, `typing-inspection`.
  Nothing went red because both lock checks in `ci.yml` assert only that every `pyproject.toml`
  dependency is **present** in the CPU lock, never that its version agrees with anything.
  `requirements-cpu.lock` is now DERIVED from `requirements.lock` (`--constraint requirements.lock`,
  plus `--index-strategy unsafe-best-match` so the constraint can be met from PyPI where the PyTorch
  CPU index carries an older `setuptools`, and `--python-version 3.14` to match the image), making
  the shared pins equal by construction; the recipe lives in the lock header.
  `tests/test_dockerfile_cpu_torch_pin.py::test_cpu_lock_is_the_gpu_lock_minus_the_cuda_stack`
  asserts that set equality, with `test_gpu_lock_still_pins_the_cuda_stack` guarding it against
  going vacuous. Separately, `ci.yml`'s `unit-tests` job installed torch **unpinned** while the
  image pins it, so the suite tested 2.14.0 against an image shipping 2.12.0; it now reads
  `ARG TORCH_VERSION` out of the `Dockerfile` (one source of truth, asserted by two new tests)
  and installs that version on both platform arms. `ARG TORCH_VERSION` itself moves 2.12.0 ->
  2.14.0, so the image and CI now ship and test the same torch. Follow-up 6b of juniper-ml
  `prompts/thread-handoff_automated-prompts/HANDOFF_2026-09-08_container-registry-rollout-wave-2-opened-and-the-cuda-class-in-three-shapes.md`;
  this makes follow-up 6c's drift **detectable**, and 6c itself -- teaching `lockfile-update.yml`
  to regenerate both locks -- lands separately.
- **`util/check_image_cpu_only.py` let the `cuda-*` family through, and the merge job's
  digest-identity step accepted any number of linux images per pushed digest.** The 2026-09-07 CUDA
  image carried `cuda-toolkit`, `cuda-bindings` and `cuda-pathfinder` next to the `nvidia-*` wheels
  and `triton`; the census forbade only the latter two families, so an image with torch `X+cpu` plus
  those three would have read `cuda_stack=0`. It now forbids `nvidia-*`, `cuda-*` and `triton`.
  `publish-image.yml`'s merge job also asserts that each pushed per-arch digest resolves to exactly
  **one** linux image whose architecture is the digest file's name, so a multi-platform index could
  never count an image the census did not run on as verified. Both pinned by
  `tests/test_dockerfile_cpu_torch_pin.py`. Follow-up 6a of juniper-ml
  `prompts/thread-handoff_automated-prompts/HANDOFF_2026-09-08_container-registry-rollout-wave-2-opened-and-the-cuda-class-in-three-shapes.md`.
- **The container image shipped CUDA torch (`2.12.1+cu130`) plus the full `nvidia-*` /
  `triton` stack -- 2.9 GB -- despite being designed CPU-only.** `Dockerfile` installed torch
  *unpinned* from the PyTorch CPU index and then installed `requirements-cpu.lock` with **no
  index flags**. The lock excludes torch (`--no-emit-package torch`) but pins torch's
  transitive deps for the 2.12.0 it was compiled against (`setuptools==70.2.0`), so the
  newest CPU wheel (2.14.0, which needs `setuptools>=77.0.3`) was rejected as inconsistent
  and pip re-resolved torch **from PyPI only** -- the CUDA build, which drags in the NVIDIA
  stack. Now `ARG TORCH_VERSION` pins torch to the lock header's `+cpu` version in **both**
  installs, the lock install carries `--extra-index-url https://download.pytorch.org/whl/cpu`
  (not `--index-url`: the CPU index 403s `pydantic` and `websockets`), and `pip check` gates
  the builder. `util/check_image_cpu_only.py` asserts the contract *inside* the image --
  exactly the pinned `+cpu` version, `torch.version.cuda is None`, and **no** `nvidia-*` /
  `triton` distribution (the census defeats the vacuous "install the CPU wheel last" fix,
  which swaps `torch` and leaves the orphaned CUDA wheels in place) -- on the PR smoke test
  **and** on the publish path: per arch, by digest, before any tag is written, then against
  the tag in the merge job. `publish-image.yml` also fails a release that produced no `X.Y.Z`
  image tag, which `docker/metadata-action` otherwise only warns about. Pinned by
  `tests/test_dockerfile_cpu_torch_pin.py`. Context: juniper-ml
  `prompts/thread-handoff_automated-prompts/HANDOFF_2026-09-07_container-registry-rollout-wave-1-complete.md`
  item 1.

## [0.5.0] - 2026-07-23

### Added

- **Build provenance on `/v1/health`.** The worker now reports the source
  ``git_sha`` and ISO-8601 ``build_date`` baked into its image at build time
  (new `GIT_SHA` / `BUILD_DATE` build-args → OCI labels +
  `JUNIPER_CASCOR_WORKER_GIT_SHA` / `_BUILD_DATE` env vars in the Dockerfile,
  read by `HealthServer`). Both are ``null`` when the worker runs outside a
  provenance-stamped image (local dev / bare build). Foundation for the
  ecosystem stale-image-detection effort — see juniper-ml
  ``notes/BUILD_PROVENANCE_DESIGN_2026-06-14.md``. The image also gains the
  standard `org.opencontainers.image.revision` / `.created` / `.version`
  labels.

### Changed

- **CI: per-file coverage is now a blocking gate (ecosystem per-file coverage rollout C-5).**
  The `unit-tests` job now emits `--cov-report=json` and runs the shared
  `juniper-coverage-gap-map --enforce` gate from `juniper-ci-tools>=0.6.0,<0.7.0`,
  **failing the build** when any source file's statement coverage is below 90% or any
  packaged sub-module's pooled (statement-weighted) coverage is below 95%. This is additive
  to the existing aggregate `--cov-fail-under=80` gate; the shared tool computes statement %
  itself from `reports/coverage.json`, so the `branch = true` coverage config does not change
  the gate basis. `util/run_coverage.bash` reproduces both gates locally (the per-file gate is
  skipped with a hint when `juniper-coverage-gap-map` is not installed). See juniper-ml
  `notes/JUNIPER_ECOSYSTEM_PER_FILE_COVERAGE_ROLLOUT_SCOPING_2026-06-30.md`.

### Tests

- **Lifted per-file / pooled coverage to the ratified bars** (overall 92.5% → 95.5%
  statement-pooled) with no production-code changes. Added error-path tests for
  `http_health.py` (88.96% → 98%: request-line / header read timeouts, empty / oversize /
  non-ASCII request lines, the never-crash 500 outer handler, and the missing-`resource`-module
  fallback), `ws_connection.py` (receive-when-disconnected, the `ConnectionClosed` unwind, the
  best-effort `close()` swallow, and the mTLS `load_verify_locations` / `load_cert_chain`
  branches), and `task_executor.py` (tensor→float-list correlation coercion and the
  `_get_activation_function` lowercase-retry / unknown-name fallback). Every source file is now
  ≥90% statement and the `juniper_cascor_worker` sub-module pools to 96.83%.

### Fixed

- **`juniper_cascor_worker.__version__` aligned `0.3.0` → `0.4.0`** to match
  `pyproject.toml` `[project].version` and `AGENTS.md`. The health probe reports
  the installed-distribution version via `importlib.metadata`, so this stale
  module constant was latent, but it could mislead code importing `__version__`
  directly.
- **`cli.py` now routes env reads through `_resolve` so `_FILE` indirection
  is honored at the production entry point**. The `_FILE`-suffix support
  shipped in [#94](https://github.com/pcalnon/juniper-cascor-worker/pull/94)
  only fixed `config._resolve` / `WorkerConfig.from_env`; the WebSocket-mode
  CLI (`_run_websocket`) and legacy-mode CLI (`_run_legacy`) both called
  `juniper_config_tools.env_with_legacy_alias` **directly** — which has no
  `_FILE` handling. End-to-end verification against the rebuilt worker image
  after #94 surfaced the gap immediately: cascor's `api_keys` populated
  correctly, manual `WorkerConfig.from_env()` inside the container returned
  the token, but the production `cli.main()` path still produced
  `auth_token=""` because `args.auth_token or env_with_legacy_alias(...)`
  never looked at `CASCOR_AUTH_TOKEN_FILE`. Workers 403'd on every WS
  handshake.

  All six `env_with_legacy_alias(...)` call sites in `cli.py` are now
  `_resolve(None, ...)` — same name pair, same precedence, plus `_FILE`
  indirection. The helper import is preserved (pinned by the CFG-06
  source-scope lint) so the dependency surface is unchanged. The lint's
  error message was updated to acknowledge both `_resolve` (preferred —
  honors `_FILE`) and `env_with_legacy_alias` (no `_FILE` support) as
  acceptable resolvers.

  New regression tests in `tests/test_resolve_file_indirection.py`:
  `TestCliFileIndirection` (2 tests) drives `cli._run_websocket` with a
  fake `CascorWorkerAgent` and mocked `signal.signal` / `asyncio.run`,
  pinning that `CASCOR_AUTH_TOKEN_FILE` (legacy `_FILE`) and
  `JUNIPER_CASCOR_WORKER_AUTH_TOKEN_FILE` (canonical `_FILE`) both flow
  through `cli.main()` into `WorkerConfig.auth_token`.

### Added

- **`_FILE`-suffix indirection in `_resolve`**: every env var the worker resolves
  (`JUNIPER_CASCOR_WORKER_*` canonical names and their legacy aliases) now
  honors a `<NAME>_FILE` companion that contains the path to a file with the
  value. The file's content is read with `strip()`, matching the
  Docker-secrets / k8s-secrets convention. Order of precedence per name pair:
  canonical `_FILE` → canonical direct → legacy `_FILE` (with one
  `DeprecationWarning`) → legacy direct (existing warning shape preserved) →
  default. Missing / empty / unreadable files fall through silently so an
  un-populated Docker secret doesn't masquerade as a deliberate empty value.

  Closes the gap that left worker → cascor auth silently broken under
  juniper-deploy's DEPLOY-09 hardening (compose sets
  `CASCOR_AUTH_TOKEN_FILE=/run/secrets/cascor_auth_token` and mounts the
  secret file, but pre-fix `_resolve` only read env-var values — worker
  booted with `auth_token=""`). New regression suite at
  `tests/test_resolve_file_indirection.py` (16 tests) pins canonical `_FILE`
  precedence, legacy `_FILE` deprecation-warning shape (names both legacy
  and canonical `_FILE` vars), file-content stripping, fall-through on
  missing / empty / unreadable / directory paths, production-path
  (`os.environ`) parity, and `WorkerConfig.from_env` end-to-end resolution
  from `CASCOR_AUTH_TOKEN_FILE`.

  Production `_resolve` no longer delegates to
  `juniper_config_tools.env_with_legacy_alias`; the helper does not currently
  understand the `_FILE` suffix and adding that handling outside it would
  duplicate the env lookup. Once `juniper_config_tools >= 0.2` supports
  `_FILE` natively, the inline path can collapse back to a delegation. The
  helper remains imported (pinned by the CFG-06 source-scope lint) so the
  dependency surface is unchanged.

### Fixed

- **Lockfile**: `requirements-cpu.lock` regenerated to include `juniper-config-tools==0.1.0`. PR [#88](https://github.com/pcalnon/juniper-cascor-worker/pull/88) patched the same CFG-06 fallout in `requirements.lock` but missed the CPU-only sibling, leaving the CI `Check requirements-cpu.lock contains every pyproject dep` step annotating every PR. Transitive pins refreshed alongside: `filelock` 3.25.2 → 3.29.0, `fsspec` 2026.2.0 → 2026.4.0, `numpy` 2.4.3 → 2.4.4. The CPU-only Docker container build now resolves all worker runtime deps from a single lockfile.

## [0.4.0] - 2026-05-23

### Changed

- **CFG-06** (v7 roadmap §20): all 15 worker env vars renamed from bare `CASCOR_*` (or partial-scope `CASCOR_WORKER_*`) to the ecosystem-canonical `JUNIPER_CASCOR_WORKER_*` prefix. Legacy names continue to work via the shared `juniper-config-tools>=0.1.0,<0.2.0` alias-with-deprecation helper (added as a new runtime dep — stdlib-only, does not regress the `tests/test_no_pydantic_at_runtime.py` invariant). Each legacy use emits one `DeprecationWarning` per process naming both old + new env-var names. Affected constants: `ENV_*` in `juniper_cascor_worker/constants.py:151-165` now hold canonical names; new `LEGACY_ENV_*` constants hold the bare-`CASCOR_*` / `CASCOR_WORKER_*` legacy values. `WorkerConfig.from_env()` and `cli.py` route all reads through the helper; the dual-legacy `auth_token` chain (`CASCOR_AUTH_TOKEN` + `CASCOR_API_KEY` → `JUNIPER_CASCOR_WORKER_AUTH_TOKEN`) is preserved. **Version bumped 0.3.0 → 0.4.0** (additive runtime dep + behaviour-change-with-warning warrants a minor). New regression suite at `tests/test_cfg_06_env_prefix_aliases.py` (85 tests) pins the per-field × 4-env-state matrix (14 × 4 = 56 cases), the dual-legacy chain (4 cases), the `from_env(env: Mapping)` test-injection contract (5 cases, see below), source-level scope guards on `config.py` + `cli.py` (no raw `os.getenv("CASCOR_*")`), and the no-pydantic-at-runtime invariant (3 subprocess-isolated cases including juniper-config-tools itself). Mirrors the cascor CFG-03/05 pattern; follows the proven juniper-doc-tools / juniper-ci-tools migration shape with juniper-config-tools as the new shared package home (Wave 0 + Wave 1 + Wave 2 of the [juniper-config-tools PyPI migration plan](https://github.com/pcalnon/juniper-ml/blob/main/notes/JUNIPER_2026-05-22_JUNIPER-ML_CONFIG-TOOLS-PYPI-MIGRATION-PLAN.md)).
- **CFG-06 (test-injection contract, Open Q §10.4 resolution)**: `WorkerConfig.from_env(env: Mapping[str, str] | None = None)` now accepts an explicit env mapping. When `None` (the default and production path), reads from `os.environ` via `juniper_config_tools.env_with_legacy_alias`. When provided, reads from the mapping via a local `_resolve` adapter that mirrors the helper's semantics (same warning text, `stacklevel=2`, once-per-location). The duplication is deliberate; `_resolve` collapses to a single delegation when juniper-config-tools 0.2.0 adds the `env` kwarg. Tests can now inject `from_env(env={...})` instead of `monkeypatch.setenv(...)` for cleaner test surfaces.
- **CFG-06 docs sweep** (follow-up #3 from the design doc §7 rollout plan; juniper-deploy half shipped via juniper-deploy [#80](https://github.com/pcalnon/juniper-deploy/pull/80)). Operator-facing env-var documentation updated to canonical `JUNIPER_CASCOR_WORKER_*` names with a "Legacy env-var names" section preserving the legacy → canonical mapping for in-flight migrations:
  - `AGENTS.md` — WebSocket-mode + Legacy-mode env-var tables + CLI-flag-default tables now use canonical names; new `### Legacy env-var names` subsection with the 15-row legacy → canonical mapping (incl. the dual-legacy `CASCOR_AUTH_TOKEN` + `CASCOR_API_KEY` → `JUNIPER_CASCOR_WORKER_AUTH_TOKEN` row).
  - `README.md` — WebSocket-mode + Legacy-mode env-var tables now use canonical names; cross-link to `AGENTS.md#legacy-env-var-names` for the mapping.
  - `Dockerfile` — baked `ENV` defaults switched from `CASCOR_SERVER_URL` / `CASCOR_HEARTBEAT_INTERVAL` to the canonical `JUNIPER_CASCOR_WORKER_*` names so operators running the image bare (no compose) don't see DeprecationWarnings by default. Run-line example in the file header comment updated to match.

### Added

- **`util/test_agents_md_version_drift.py`** -- portable port of juniper-ml's lint test pinning `AGENTS.md`'s `**Version**:` header to `pyproject.toml`'s `[project].version`. Catches the failure class where a `pyproject.toml` bump leaves the agent-facing contract stale. Preventive-only here: cascor-worker's `AGENTS.md` and `pyproject.toml` are already in sync at `0.4.0`. Wired into the CI tests job next to the existing `test_workflow_script_paths.py` lint.

- **METRICS-MON R3.7 (soak complete)**: macOS leg of the unit-tests CI matrix flipped from `experimental: true` → `experimental: false`, making the `macos-latest` (Python 3.12) leg **required**. Failures on macOS now block the job. The `continue-on-error: ${{ matrix.experimental == true }}` job-level guard is preserved as a future-proof escape hatch for future experimental matrix entries; with `experimental: false` it evaluates to `false`. Soak window 2026-05-01 → 2026-05-15 confirmed clean (per user direction). Closes the post-soak follow-up of the R3.7 fan-out.

- **METRICS-MON R3.7 / seed-(R1.3 design)**: macOS leg added to the unit-tests CI matrix. `.github/workflows/ci.yml::unit-tests` now runs on `${{ matrix.os }}` with a single new `macos-latest` (Apple Silicon / ARM) entry pinned to Python 3.12; Linux legs (Python 3.12 + 3.13 + 3.14) are unchanged. The macOS leg starts in **`continue-on-error: true`** mode for a 2-week soak (2026-04-30 → 2026-05-14) so platform-divergence failures (cross-platform `rss_mb` sampling, POSIX-only assumptions) surface in CI without blocking PRs while environment-specific issues are identified. The torch wheel install branches by OS — Linux uses the CPU-only PyTorch index (`https://download.pytorch.org/whl/cpu`) which has no macOS-arm64 wheels; macOS uses the default PyPI index which does. After the soak, flip the include block's `experimental` flag to `false` to make the macOS leg required. Closes the cascor-worker leg of [METRICS_MONITORING_R3_ENTRY_PLAN_2026-04-30.md](https://github.com/pcalnon/juniper-ml/blob/main/notes/code-review/METRICS_MONITORING_R3_ENTRY_PLAN_2026-04-30.md) §3 Q1.

### Changed

- **METRICS-MON R2.2.6 / seed-05**: worker now consumes the shared `juniper-cascor-protocol>=0.1.0` package as a runtime dependency to single-source the `/ws/v1/workers` wire-protocol surface.
  - `juniper_cascor_worker/constants.py` — the `MSG_TYPE_*` `Final[str]` literals are now derived from `juniper_cascor_protocol.worker.WorkerMessageType` rather than declared inline. The string values are byte-identical to the previous declarations (`"register"`, `"heartbeat"`, `"task_assign"`, `"task_result"`, `"registration_ack"`, `"result_ack"`, `"token_refresh"`, `"error"`, `"connection_established"`); a future cascor-server rename of any wire string would propagate here automatically.
  - `juniper_cascor_worker/worker.py::_encode_binary_frame` — delegates to `juniper_cascor_protocol.worker.BinaryFrame.encode` so the on-the-wire bytes for outbound tensor frames are guaranteed to match the cascor server's encoder. Encoded output is byte-identical to the pre-migration implementation (verified by `test_encode_binary_frame_uses_shared_codec`).
  - `juniper_cascor_worker/worker.py::_decode_binary_frame` — **kept local intentionally**. The worker enforces stricter SEC-18 bounds (`BINARY_FRAME_MAX_TOTAL_ELEMENTS = 100_000_000`, `BINARY_FRAME_MAX_DTYPE_LEN = 32`) than the shared lib's defaults, and replacing with `juniper_cascor_protocol.worker.BinaryFrame.decode` would relax the dtype-length cap from 32 to 64 bytes. Round-tripping with the shared encoder still works (verified by `test_local_decoder_still_round_trips_with_shared_encoder`).
  - The dispatch loop in `CascorWorkerAgent._run` now emits a **structured** WARNING log line `juniper_cascor_worker_unrecognized_ws_frame` (with `type` and `worker_id` extra keys) when an inbound JSON frame's `type` is not one of the recognized `MSG_TYPE_*` values. Replaces the previous unstructured `logger.warning("Unknown message type: %s", msg_type)` so log shippers (Loki, etc.) can count unrecognized frames per worker pod without the worker depending on `prometheus-client` (per the R2 exit-gate decision, the worker does not gain a `/metrics` endpoint).
  - **No Pydantic at runtime**: importing any worker module — `juniper_cascor_worker`, `juniper_cascor_worker.constants`, `juniper_cascor_worker.worker`, `juniper_cascor_worker.cli`, `juniper_cascor_worker.config`, `juniper_cascor_worker.http_health`, `juniper_cascor_worker.task_executor`, `juniper_cascor_worker.ws_connection` — does not place `pydantic` in `sys.modules`. The Pydantic wheel ships on disk as a transitive dep of `juniper-cascor-protocol`, but the worker only imports `juniper_cascor_protocol.worker.*` (numpy-only) and never crosses the envelope subpackage. Pinned by the new test suite at `tests/test_no_pydantic_at_runtime.py` (6 tests across the public worker import surface).
  - See [`notes/code-review/METRICS_MONITORING_R2.2_WS_FRAME_SCHEMA_DESIGN_2026-04-29.md`](https://github.com/pcalnon/juniper-ml/blob/main/notes/code-review/METRICS_MONITORING_R2.2_WS_FRAME_SCHEMA_DESIGN_2026-04-29.md) §Q3 in juniper-ml for the rationale.

### Added

- **METRICS-MON R1.3 / seed-04**: HTTP health-probe surface for the worker.
  - New `juniper_cascor_worker/http_health.py` module — `HealthServer` class hand-rolled on `asyncio.start_server` (no new dependencies; FastAPI/uvicorn deliberately not added to the slim worker image). Hosts three GET endpoints on a configurable port (default `8210`, localhost-only):
    - `GET /v1/health` — backwards-compatible no-op (`{"status": "ok", "worker_id": ..., "version": ...}`, 200).
    - `GET /v1/health/live` — runs an in-process tick (WS connection bound + heartbeat counter fresh) within a 250 ms budget; 503 + `{"status": "unresponsive", ...}` on tick failure or budget exceedance.
    - `GET /v1/health/ready` — required deps are WS connected AND registration handshake complete; 503 + `status="not_ready"` + `X-Juniper-Readiness` header otherwise.
  - Hand-rolled HTTP/1.1 handler accepts `GET` only, caps total request bytes at 4096, applies a 2 s read timeout, rejects malformed request lines and oversize headers, and survives bad requests without crashing the listener.
  - **Enriched heartbeat payload** (`MSG_TYPE_HEARTBEAT`): now sends `in_flight_tasks`, `last_task_completed_at`, `rss_mb`, `tasks_completed`, `tasks_failed` alongside the existing `worker_id` + `timestamp`. Cascor's `WorkerRegistration` accepts these (see companion juniper-cascor PR) and surfaces them on `/v1/workers`.
  - **Task accounting** wired around `_handle_task_assign`: `try/finally` increments `in_flight_tasks` at start, decrements at end, sets `last_task_completed_at = time.time()`, and increments `tasks_completed` on training success or `tasks_failed` on protocol rejection / timeout / exception. Liveness counter bumps on each task completion AND each heartbeat send so progress in the message-loop thread is an additional liveness signal.
  - **Config**: new `health_port` and `health_bind` fields on `WorkerConfig` (defaults `8210` / `127.0.0.1`); env vars `CASCOR_WORKER_HEALTH_PORT` and `CASCOR_WORKER_HEALTH_BIND`. Validation ensures port is in `[1, 65535]` and bind host is non-empty.
  - **Cross-platform `rss_mb` sampling**: Linux uses `ru_maxrss / 1024` (kilobytes → MB); macOS uses `ru_maxrss / 1024**2` (bytes → MB). Falls back to `0.0` on platforms without `resource` (e.g. Windows). No `psutil` dependency.
  - See [`notes/code-review/METRICS_MONITORING_R1.3_WORKER_HEARTBEAT_DESIGN_2026-04-27.md`](https://github.com/pcalnon/juniper-ml/blob/main/notes/code-review/METRICS_MONITORING_R1.3_WORKER_HEARTBEAT_DESIGN_2026-04-27.md) in juniper-ml for the cross-repo contract. Companion PRs: cascor (merged) and juniper-deploy (forthcoming, two-step rollout — chart adds the wiring with `worker.healthcheck.enabled=false` first, flag flip after staging burn-in).
- New `juniper_cascor_worker/constants.py` module centralizing wire-protocol message-type discriminators (`MSG_TYPE_*`), binary-frame header format (`BINARY_FRAME_*`), auth header / env var names (`AUTH_*`, `ENV_*`), and worker tuning defaults previously embedded as inline literals across `worker.py`, `task_executor.py`, `ws_connection.py`, `config.py`, and `cli.py`.

### Changed

- All five worker-package modules now import from `juniper_cascor_worker.constants` instead of embedding literals (~70 replacements total).
- `MSG_TYPE_*` and `BINARY_FRAME_*` constants are guaranteed bit-identical to the cascor server's `MessageType(StrEnum)` and `BinaryFrame` struct format — verified by Wave 5 cross-repo alignment checks. Drift here would silently break worker/server connectivity.
- `AGENTS.md` gained a new "Constants" section documenting categories, server alignment, and contribution rules.

### Notes

- No public API changes; `WorkerConfig`, `CascorWorkerAgent`, `CandidateTrainingWorker`, CLI flags, and exception hierarchy are all unchanged.
- All 130 existing tests pass without modification; pre-commit (22 hooks) is clean.

## [0.3.0] - 2026-04-08

**Summary**: WebSocket-based worker rewrite — `CascorWorkerAgent` replaces `CandidateTrainingWorker` as the default operating mode. Auth token rename, TLS/mTLS support, Docker and systemd deployment infrastructure, and continued security hardening.

### Added: [0.3.0]

- WebSocket-based `CascorWorkerAgent` as new default operating mode (`worker.py`)
- `WorkerConnection` WebSocket transport with TLS/mTLS support and exponential backoff reconnection (`ws_connection.py`)
- `task_executor` module: isolated candidate training pipeline with dynamic `CandidateUnit` import (`task_executor.py`)
- Binary tensor frame encoding/decoding protocol (struct-encoded shape, dtype, raw numpy data)
- Worker capability reporting (CPU cores, GPU info, package versions)
- Heartbeat keepalive loop for connection health monitoring
- `--auth-token` CLI flag (replaces `--api-key`)
- `CASCOR_AUTH_TOKEN` environment variable (`CASCOR_API_KEY` retained as fallback)
- TLS support: `--tls-cert`, `--tls-key`, `--tls-ca` CLI flags for mTLS client authentication
- `--legacy` CLI flag to opt into deprecated BaseManager mode
- Docker multi-stage build (`Dockerfile`) with CPU-only PyTorch, non-root user
- `requirements.lock` via `uv pip compile` for reproducible builds
- `.dockerignore` for optimized Docker context
- `scripts/juniper-cascor-worker.service` systemd user service unit
- `scripts/juniper-cascor-worker-ctl` management CLI script for host-level deployment

### Changed: [0.3.0]

- Default mode is now WebSocket (no `--legacy` flag needed)
- Build system requires `setuptools>=82.0` (CVE fix for older setuptools vulnerabilities)
- GitHub Actions updated to SHA-pinned versions: `actions/cache` 4.2.3->5.0.4, `actions/upload-artifact` 4.6.0->7.0.0, `actions/setup-python` 5.6.0->6.2.0, `github/codeql-action` 3.28.0->4.35.1

### Deprecated: [0.3.0]

- `CandidateTrainingWorker` (BaseManager/legacy mode) — use `CascorWorkerAgent`; emits `DeprecationWarning`
- `--api-key` CLI flag — use `--auth-token`
- `CASCOR_API_KEY` environment variable — use `CASCOR_AUTH_TOKEN`

### Fixed: [0.3.0]

- Resolved pre-commit Bandit B105 false positives on test fixture credential values
- Stripped `+cpu` local version from torch for pip-audit resolution
- Fixed isort multi-line import formatting in `test_worker_agent.py`

### Security: [0.3.0]

- `setuptools` minimum version bumped to `>=82.0` to address CVE in older versions
- Pre-commit Bandit security scanning adjusted for auth_token test fixtures
- pip-audit dependency vulnerability scanning in CI (`strip +cpu` fix for torch compatibility)

## [0.2.0] - 2026-03-03

**Summary**: Security hardening — required auth key (breaking change) and scheduled security scanning. Also includes previously unreleased CI/CD improvements.

### Security: [0.2.0]

- **BREAKING**: Removed hardcoded default `"juniper"` auth key; `WORKER_AUTH_KEY` environment variable is now REQUIRED
- Added auth key validation at startup — fails with clear error message if not set

### Added: [0.2.0]

- `.github/workflows/security-scan.yml` — Weekly scheduled security scanning (Bandit, pip-audit)
- Cross-repo CI dispatch to juniper-cascor
- Dependabot configuration for automated dependency updates
- CODEOWNERS file for PR review routing
- SOPS config and `.env.example` for secrets management
- This CHANGELOG

### Changed: [0.2.0]

- SHA-pinned all GitHub Actions to immutable commit hashes
- Expanded `.gitignore` to cover all `.env` variants
- Updated tests for mandatory auth key requirement

### Technical Notes: [0.2.0]

- **SemVer impact**: MINOR (breaking auth key change, but pre-1.0)
- **Test count**: 46 passed, 0 failed
- **Part of**: Cross-ecosystem security audit (7 repos, 24 findings)

## [0.1.1] - 2026-03-12

**Summary**: CI/CD hardening, pre-commit hooks, documentation suite, and Dependabot-driven GitHub Actions version bumps.

### Added: [0.1.1]

- Pre-commit hooks configuration: black, isort, flake8, mypy, bandit, shellcheck, yamllint, markdownlint (`.pre-commit-config.yaml`)
- `.markdownlint.yaml` with Juniper ecosystem 512-char line length
- Enhanced CI pipeline with pre-commit, unit tests, security scans, build verification, and quality gate (`.github/workflows/ci.yml`)
- Documentation suite: `DOCUMENTATION_OVERVIEW.md`, `QUICK_START.md`, `REFERENCE.md` (`docs/`)
- Developer cheatsheet (`docs/DEVELOPER_CHEATSHEET.md`)
- AGENTS.md with thread handoff and worktree procedures
- Ecosystem compatibility matrix in README
- Documentation link validation in CI (`scripts/check_doc_links.py`)
- Dependency documentation generation in CI (`scripts/generate_dep_docs.sh`)
- V2 worktree cleanup procedure (fixes CWD-trap bug)

### Changed: [0.1.1]

- Line length standardized to 512 for black, isort, flake8
- Removed Python 3.14 from black target versions
- GitHub Actions bumped: `actions/checkout` 4->6, `actions/setup-python` 5->6, `actions/upload-artifact` 4->6

## [0.1.0] - 2026-02-22

### Added

- Initial release of `juniper-cascor-worker`
- `CandidateTrainingWorker` class for distributed candidate training
- `WorkerConfig` dataclass with environment variable configuration
- CLI entry point (`juniper-cascor-worker`)
- Type annotations with `py.typed` marker
- Unit test suite with 80%+ coverage
- CI/CD pipeline with GitHub Actions
- PyPI and TestPyPI trusted publishing
- README with usage documentation
- Ecosystem compatibility matrix
- AGENTS.md with thread handoff and worktree procedures

[Unreleased]: https://github.com/pcalnon/juniper-cascor-worker/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/pcalnon/juniper-cascor-worker/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/pcalnon/juniper-cascor-worker/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/pcalnon/juniper-cascor-worker/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/pcalnon/juniper-cascor-worker/releases/tag/v0.1.0
