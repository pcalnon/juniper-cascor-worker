"""An installed worker on an external host writes its logs under ``$HOME`` and nowhere else.

LR-C6 of juniper-ml's logging requirements. The checks need the wheel installed where the worker cannot write, on a
filesystem that is read-only but for ``$HOME``. ``util/test_installed_wheel.bash`` builds that and sets the variable
below; elsewhere the module skips. Each check runs in a subprocess, because ``conftest.py`` moves the default log
directory for everything that runs inside pytest.
"""

import os
import re
import subprocess  # nosec B404 - runs the installed worker with a fixed argv
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(not os.environ.get("JUNIPER_CASCOR_WORKER_TEST_WHEEL"), reason="needs util/test_installed_wheel.bash's read-only filesystem")

LOG_ROOT = Path.home() / ".local" / "state" / "juniper"

# A real candidate, trained through the worker's own entry point for one task. On a GPU host it opens a CUDA context
# only when its seed draws a non-zero count of values to discard: seed 3 does, 1 and 2 do not.
CANDIDATE = """
import numpy as np
from juniper_cascor_worker.cli import configure_logging
from juniper_cascor_worker.task_executor import execute_training_task

configure_logging("DEBUG")
rng = np.random.default_rng(0)
result, _ = execute_training_task(
    {"input_size": 2, "activation_name": "Tanh", "candidate_index": 0, "candidate_uuid": "wheel", "candidate_seed": 3, "random_value_scale": 1.0, "random_max_value": 5.0, "sequence_max_value": 3.0},
    {"epochs": 2, "learning_rate": 0.01, "display_frequency": 1},
    {name: rng.standard_normal((8, width)).astype(np.float32) for name, width in (("candidate_input", 2), ("y", 1), ("residual_error", 1))},
)
assert result["success"], result["error_message"]
"""


def _custom_mode_env() -> dict[str, str]:
    """This environment, with both loggers in the mode an external host gets. A container's own default is 12factor."""
    return {**os.environ, "JUNIPER_CASCOR_WORKER_LOG_MODE": "custom", "JUNIPER_CASCOR_LOG_MODE": "custom"}


def test_only_home_is_writable_and_the_package_is_the_installed_one():
    import juniper_cascor_worker

    package = Path(juniper_cascor_worker.__file__).parent
    assert package.is_relative_to(sys.prefix)
    for directory in (package, Path(sys.prefix), Path("/tmp"), Path("/var/log")):  # nosec B108 - asserted unwritable
        with pytest.raises(OSError):
            (directory / "probe").touch()


def test_the_command_logs_under_home():
    # Nothing listens on port 9, so the worker logs its start and keeps retrying until it is stopped.
    command = ["juniper-cascor-worker", "--server-url", "ws://127.0.0.1:9/ws/v1/workers"]
    with subprocess.Popen(command, env=_custom_mode_env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:  # nosec B603
        try:
            _, stderr = process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            process.terminate()
            _, stderr = process.communicate(timeout=15)
    text = (LOG_ROOT / "cascor-worker" / "logs" / f"cascor-worker.{process.pid}.log").read_text(encoding="utf-8")
    assert "Starting WebSocket worker" in text
    assert "Read-only file system" not in stderr


def test_a_candidate_logs_under_home():
    result = subprocess.run([sys.executable, "-c", CANDIDATE], env=_custom_mode_env(), capture_output=True, text=True, check=False)  # nosec B603
    assert result.returncode == 0, result.stderr
    assert "Read-only file system" not in result.stderr
    files = list((LOG_ROOT / "juniper-cascor" / "logs").glob("juniper_cascor.*.log"))
    assert files and all(file.stat().st_size > 0 for file in files), result.stderr


def test_candidates_in_many_processes_write_whole_records_to_one_stdout(tmp_path):
    # LR-C5's hazard, which LR-C7 repeats: processes that append to one stream tear or interleave their records.
    script = tmp_path / "pool.py"
    script.write_text(
        "import multiprocessing as mp\n"
        f"CANDIDATE = {CANDIDATE!r}\n"
        "def train():\n    exec(CANDIDATE, {})\n"
        "if __name__ == '__main__':\n"
        "    workers = [mp.get_context('forkserver').Process(target=train) for _ in range(4)]\n"
        "    [worker.start() for worker in workers]\n    [worker.join() for worker in workers]\n"
        "    assert [worker.exitcode for worker in workers] == [0] * 4\n",
        encoding="utf-8",
    )
    env = {**os.environ, "JUNIPER_CASCOR_WORKER_LOG_MODE": "12factor", "JUNIPER_CASCOR_LOG_MODE": "12factor"}
    result = subprocess.run([sys.executable, str(script)], env=env, capture_output=True, text=True, check=False)  # nosec B603
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    torn = [line for line in lines if len(re.findall(r"\(\d{4}-\d\d-\d\dT[\d:.]+Z\) \[[A-Z]+\]", line)) != 1]
    assert len(lines) > 100 and not torn, torn[:5]


@pytest.mark.skipif(not os.environ.get("JUNIPER_CASCOR_WORKER_TEST_GPU"), reason="needs util/test_installed_wheel.bash --gpu")
def test_a_candidate_opens_a_cuda_context():
    # Without this, the GPU run would pass on a host where CUDA failed to start and everything ran as on a CPU.
    check = "import torch\nassert torch.cuda.is_initialized()\n"
    result = subprocess.run([sys.executable, "-c", CANDIDATE + check], env=_custom_mode_env(), capture_output=True, text=True, check=False)  # nosec B603
    assert result.returncode == 0, result.stderr
