#!/usr/bin/env bash
# Run the worker's tests against its installed wheel, on a filesystem where only $HOME is writable.
#
# LR-C6 of juniper-ml's logging requirements: an external host installs the wheel, shares no
# filesystem with the server, and gives the worker nowhere to write but its home. A container with a
# read-only root and a tmpfs home is that host. The checkout is not in it, so an import that only
# worked from the source tree fails here.
#
# Usage: bash util/test_installed_wheel.bash [--python VERSION] [--gpu]
#   --python VERSION   the python:<VERSION>-slim image to use (default 3.14)
#   --gpu              run on this host's NVIDIA GPU, with PyPI's CUDA torch (LR-C7). Passes the device nodes
#                      and the driver's libraries in, so Docker needs no NVIDIA runtime. Linux x86-64 only.
#
# Needs Docker. Exit status is pytest's; 2 is a usage error.
set -euo pipefail

REPO_ROOT="$(dirname "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)")"
PYTHON=3.14
GPU=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --python) PYTHON="${2:?--python requires a VERSION}"; shift 2 ;;
        --gpu) GPU=1; shift ;;
        -h|--help) sed -n '2,/^set /{/^set /d;s/^# \{0,1\}//p}' "${BASH_SOURCE[0]}"; exit 0 ;;
        *) echo "test_installed_wheel: unknown argument: $1 (see --help)" >&2; exit 2 ;;
    esac
done

# The torch the worker's image ships.
TORCH_VERSION="$(sed -n 's/^ARG TORCH_VERSION=//p' "$REPO_ROOT/Dockerfile")"
: "${TORCH_VERSION:?the Dockerfile declares no ARG TORCH_VERSION}"

TORCH_ARGS=("torch==${TORCH_VERSION}+cpu" --index-url https://download.pytorch.org/whl/cpu)
RUN_ARGS=()
if [[ "$GPU" == 1 ]]; then
    TORCH_ARGS=("torch==${TORCH_VERSION}")
    for node in /dev/nvidia0 /dev/nvidiactl /dev/nvidia-uvm; do
        [[ -e "$node" ]] || { echo "test_installed_wheel: --gpu needs $node, which this host lacks" >&2; exit 2; }
        RUN_ARGS+=(--device "$node")
    done
    for name in libcuda.so.1 libnvidia-ml.so.1 libnvidia-ptxjitcompiler.so.1; do
        library="$(ldconfig -p | awk -v name="$name" '$1 == name && /x86-64/ && !found++ {print $NF}')"
        [[ -n "$library" ]] || { echo "test_installed_wheel: --gpu needs the driver's $name" >&2; exit 2; }
        RUN_ARGS+=(-v "$(readlink -f "$library"):/opt/nvidia/$name:ro")
    done
    RUN_ARGS+=(-e LD_LIBRARY_PATH=/opt/nvidia -e JUNIPER_CASCOR_WORKER_TEST_GPU=1)
fi

mkdir -p "${TMPDIR:-${REPO_ROOT}/tmp}"
CONTEXT="$(mktemp -d "${TMPDIR:-${REPO_ROOT}/tmp}/installed-wheel.XXXXXX")"
trap 'rm -rf "$CONTEXT"' EXIT
mkdir "$CONTEXT/src" "$CONTEXT/suite"
cp -r "$REPO_ROOT"/{pyproject.toml,README.md,LICENSE,juniper_cascor_worker} "$CONTEXT/src/"
cp -r "$REPO_ROOT"/{pyproject.toml,tests} "$CONTEXT/suite/"
# These read the repository's own files (Dockerfile, workflows, util/), which no external host has.
for name in check_image_no_secrets check_image_serves cuda_lock_follows_dockerfile_torch dockerfile_cpu_torch_pin \
    gitleaks_pr_scan lockfile_commit_gh_failure main_verify_catchup_base memory_budget_check \
    pr_budget_alarm publish_one_artifact run_tests systemd_units; do
    rm -f "$CONTEXT/suite/tests/test_${name}.py"
done

cat > "$CONTEXT/Dockerfile" <<'DOCKERFILE'
ARG PYTHON
FROM python:${PYTHON}-slim
ARG TORCH_ARGS
RUN pip install --no-cache-dir ${TORCH_ARGS}
COPY src /build
RUN pip wheel --no-cache-dir --no-deps -w /wheels /build && rm -rf /build
RUN pip install --no-cache-dir "$(ls /wheels/*.whl)[test]" && pip check
COPY suite /suite
WORKDIR /suite
DOCKERFILE
# Run the image by the id this build printed: a tag would let two concurrent runs swap images.
IMAGE="$(docker build --quiet --build-arg "PYTHON=${PYTHON}" --build-arg "TORCH_ARGS=${TORCH_ARGS[*]}" "$CONTEXT")"

# --basetemp keeps pytest's tmp_path under the one writable directory, as TMPDIR does for tempfile.
docker run --rm --read-only --user 1000:1000 --tmpfs /home/worker:uid=1000,gid=1000,mode=0700 \
    -e HOME=/home/worker -e TMPDIR=/home/worker -e PYTHONDONTWRITEBYTECODE=1 \
    -e JUNIPER_CASCOR_WORKER_TEST_WHEEL=1 ${RUN_ARGS[@]+"${RUN_ARGS[@]}"} \
    "$IMAGE" python -m pytest -p no:cacheprovider --basetemp=/home/worker/pytest
