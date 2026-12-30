"""LR-33: LR-31's eight layers decide the worker's log level in order, in the source tree and in the built wheel.

PR 3.4 of juniper-ml's logging plan (``notes/JUNIPER_2026-12-26_JUNIPER-ECOSYSTEM_LOGGING-IMPLEMENTATION-PLAN.md``).
``juniper_logging.testing.precedence_cases`` is the table: each adjacent pair of layers twice, with the two values
swapped, all eight at once, each alone, and cascor#814. Each case sets its layers through the worker's own route for
that layer, sets logging up the way ``main()`` does (``cli.configure_logging``), then emits one INFO record from a
worker module's logger through the real handlers and checks that it appears exactly when the deciding layer's value is
INFO.

The routes: object, the level ``--log-level`` passes to ``configure_logging``; class, application config and project
config, the mappings ``configure_logging`` forwards to juniper-logging for a program that hosts the agent itself;
``JUNIPER_CASCOR_WORKER_LOG_LEVEL`` and ``JUNIPER_LOG_LEVEL``; the application constant (``cli.DEFAULT_LOG_LEVEL``);
and juniper-logging's project constant, which ``juniper_logging.configure`` holds as a literal, so the child replaces
the value it hands its resolver. Each constant is unset (``None``) unless the case sets it. Environment layers are set
before the worker package is imported unless the case lists them in ``after_import``.

One child process runs every case, importing the worker package afresh for each. By default the child imports this
source tree. With ``JUNIPER_CASCOR_WORKER_TEST_WHEEL=1`` it imports whatever is installed, and the test requires that
to be site-packages: CI's build job runs this file that way against the wheel it built (LR-73).
"""

from __future__ import annotations

import json
import os
import subprocess  # nosec B404 - runs this interpreter on a fixed script
import sys
import sysconfig
from pathlib import Path

import pytest
from juniper_logging.testing import precedence_cases

_REPO_ROOT = Path(__file__).resolve().parents[1]
_WHEEL = os.environ.get("JUNIPER_CASCOR_WORKER_TEST_WHEEL") == "1"
CASES = precedence_cases()

_CHILD = r"""
import contextlib, importlib, io, json, logging, os, sys
import juniper_logging
from juniper_logging.testing import precedence_cases

jl_configure = importlib.import_module("juniper_logging.configure")
real_resolve = jl_configure.resolve
# The log directory is under the test's tmp_path, which a CI runner puts under the system temp directory, and
# juniper-logging refuses a directory there. Lift that one refusal, as its own tests do; the prefix stays refused.
importlib.import_module("juniper_logging.sinks")._forbidden_roots = lambda: [__import__("pathlib").Path(sys.prefix).resolve()]
ENV = {"app_env": "JUNIPER_CASCOR_WORKER_LOG_LEVEL", "project_env": "JUNIPER_LOG_LEVEL"}
results, origin = {}, None
for case in precedence_cases():
    for name in ENV.values():
        os.environ.pop(name, None)
    for name in [m for m in sys.modules if m == "juniper_cascor_worker" or m.startswith("juniper_cascor_worker.")]:
        del sys.modules[name]
    for layer, value in case.settings.items():
        if layer in ENV and layer not in case.after_import:
            os.environ[ENV[layer]] = value
    cli = importlib.import_module("juniper_cascor_worker.cli")
    origin = cli.__file__
    for layer, value in case.settings.items():
        if layer in ENV and layer in case.after_import:
            os.environ[ENV[layer]] = value
    cli.DEFAULT_LOG_LEVEL = case.settings.get("app_constant")

    def resolve(param, _case=case, **kwargs):
        if param == "level":
            kwargs["project_constant"] = _case.settings.get("project_constant")
        return real_resolve(param, **kwargs)

    jl_configure.resolve = resolve
    hosted = {name: {"level": case.settings.get(layer)} for name, layer in (("class_settings", "class"), ("app_config", "app_config"), ("project_config", "project_config"))}
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cli.configure_logging(case.settings.get("object"), **hosted)
        logging.getLogger("juniper_cascor_worker.worker").info("lr33-marker")
    results[case.id] = "lr33-marker" in buf.getvalue()
print("RESULT " + json.dumps({"worker": origin, "juniper_logging": juniper_logging.__file__, "results": results}))
"""


def _run_cases(tmp_path: Path) -> dict[str, bool]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("JUNIPER_CASCOR_WORKER_LOG_", "JUNIPER_LOG_")) and k != "PYTHONPATH"}
    env.update({"JUNIPER_CASCOR_WORKER_LOG_MODE": "12factor", "JUNIPER_CASCOR_WORKER_LOG_DIR": str(tmp_path / "logs")})
    if not _WHEEL:
        env["PYTHONPATH"] = str(_REPO_ROOT)
    proc = subprocess.run([sys.executable, "-c", _CHILD], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=600, check=False)  # nosec B603 - fixed argv, this interpreter
    assert proc.returncode == 0, proc.stderr[-3000:]
    result = json.loads(next(line for line in proc.stdout.splitlines() if line.startswith("RESULT "))[len("RESULT ") :])
    print("imported:", result["worker"], "with", result["juniper_logging"])
    expected_root = Path(sysconfig.get_paths()["purelib"]).resolve() if _WHEEL else _REPO_ROOT
    assert Path(result["worker"]).resolve().is_relative_to(expected_root), f"worker imported from {result['worker']}, expected under {expected_root}"
    return result["results"]


@pytest.fixture(scope="module")
def emitted(tmp_path_factory):
    return _run_cases(tmp_path_factory.mktemp("lr33"))


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_the_higher_layer_decides(emitted, case):
    assert emitted[case.id] is (case.expected == "INFO"), f"{case.id}: {dict(case.settings)}; {case.expected_layer} ({case.expected}) should decide"


def test_the_table_covers_all_eight_layers_and_issue_814():
    assert {layer for case in CASES for layer in case.settings} == {"object", "class", "app_env", "project_env", "app_config", "project_config", "app_constant", "project_constant"}
    assert any(case.id == "issue-814" for case in CASES)


if __name__ == "__main__":
    # CI's build job runs this file as a script against the wheel it built, with JUNIPER_CASCOR_WORKER_TEST_WHEEL=1.
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        results = _run_cases(Path(tmp))
    test_the_table_covers_all_eight_layers_and_issue_814()
    failures = [case.id for case in CASES if results[case.id] is not (case.expected == "INFO")]
    if failures:
        raise SystemExit(f"FAIL: {failures}")
    print(f"PASS {len(CASES)} precedence cases")
