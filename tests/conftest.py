"""Test configuration for juniper-cascor-worker."""

import os
import sys
import sysconfig

# Free-threading interpreter guard (PEP 703 / 3.14t).
# tests/test_task_executor.py imports torch directly. The torch wheel pinned
# by the conda env is built for the regular CPython 3.14 ABI; loading it
# under the free-threading interpreter (python3.14t) raises an opaque
# "Failed to load PyTorch C extensions" error during collection. Other
# native deps (psutil, _brotli, ...) have similar ABI-mismatch failure
# modes. Bail out early with actionable instructions.
#
# Override with JUNIPER_CASCOR_WORKER_ALLOW_FREE_THREADING=1 if the env's
# native deps have been rebuilt for the cpython-314t ABI.
if sysconfig.get_config_var("Py_GIL_DISABLED") and not os.environ.get("JUNIPER_CASCOR_WORKER_ALLOW_FREE_THREADING"):
    sys.stderr.write(
        "\n"
        "ERROR: pytest is running under a free-threading CPython build (Py_GIL_DISABLED=1).\n"
        "       The active conda env's native deps (torch, psutil, _brotli, ...) are\n"
        "       built for the regular CPython ABI and fail to load under the 3.14t\n"
        "       interpreter due to PEP 703 PyObject layout changes.\n"
        "\n"
        "       Use a regular (GIL) CPython env, e.g.:\n"
        "         conda create -n JuniperCascor python=3.13 -c conda-forge -y\n"
        "         conda activate JuniperCascor && pip install -e .\n"
        "\n"
        "       To override this guard at your own risk, set\n"
        "       JUNIPER_CASCOR_WORKER_ALLOW_FREE_THREADING=1.\n"
        "\n"
    )
    raise SystemExit(2)

import importlib
import logging
from pathlib import Path

import juniper_logging
import pytest

from juniper_cascor_worker.config import WorkerConfig
from juniper_cascor_worker.constants import LOG_APP


@pytest.fixture(autouse=True)
def _isolated_logging(tmp_path, monkeypatch):
    """Keep ``cli.main()``'s logging setup inside the test: no file under the real home, no handler left behind.

    ``main()`` sets the root logger up through juniper-logging, whose custom mode writes a file in the default log
    directory. Many tests call ``main()`` with a cleared environment, so the default itself is moved under ``tmp_path``;
    a directory set through any layer still resolves as usual. The logging variables of the host shell are removed, and
    the root and audit loggers get their handlers and levels back afterwards.
    """
    # ``juniper_logging.configure`` the attribute is the function; the module of that name holds the default it reads.
    monkeypatch.setattr(importlib.import_module("juniper_logging.configure"), "default_log_dir", lambda app: tmp_path / "default-logs")
    # juniper-logging refuses a log directory under the system temp directory, which is where a CI runner puts
    # ``tmp_path``. Its own tests lift that one refusal the same way; the interpreter's prefix stays refused.
    monkeypatch.setattr(importlib.import_module("juniper_logging.sinks"), "_forbidden_roots", lambda: [Path(sys.prefix).resolve()])
    for name in list(os.environ):
        if name.startswith(("JUNIPER_LOG_", "JUNIPER_CASCOR_WORKER_LOG_")):
            monkeypatch.delenv(name)
    loggers = (logging.getLogger(), juniper_logging.audit_logger(LOG_APP))
    saved = [(logger, logger.level, logger.propagate, logger.handlers[:]) for logger in loggers]
    yield
    for logger, level, propagate, handlers in saved:
        for handler in [h for h in logger.handlers if h not in handlers]:
            logger.removeHandler(handler)
            handler.close()
        logger.setLevel(level)
        logger.propagate = propagate


@pytest.fixture()
def valid_config():
    """Return a WorkerConfig with a test authkey that passes validation."""
    return WorkerConfig(authkey="test-authkey")
