"""Constants for the JuniperCascor worker package.

Single source of truth for protocol message types, configuration defaults,
activation function names, validation bounds, and environment variable names
used across the worker codebase. Eliminates duplication previously spread
across :mod:`juniper_cascor_worker.config`, :mod:`juniper_cascor_worker.cli`,
:mod:`juniper_cascor_worker.worker`, :mod:`juniper_cascor_worker.task_executor`,
and :mod:`juniper_cascor_worker.ws_connection`.

Protocol message type strings MUST remain bit-identical to the canonical
definitions on the juniper-cascor server side
(``juniper-cascor/src/api/workers/protocol.py``::``MessageType``). Any change
here MUST be coordinated with the server's ``MessageType`` enum.
"""

from typing import Final

# METRICS-MON R2.2.6 / seed-05: single-source the wire type strings via
# the canonical StrEnum in juniper-cascor-protocol. Keeping the
# ``MSG_TYPE_*`` aliases as ``Final[str]`` preserves byte-compatibility
# with every existing import in this package while routing the values
# through one definition. ``WorkerMessageType`` is a numpy-only StrEnum
# — importing it does NOT pull Pydantic into the worker's runtime, per
# the R2 exit-gate decision (juniper-ml#168).
from juniper_cascor_protocol.worker import WorkerMessageType

# ---------------------------------------------------------------------------
# Protocol Message Types (WIRE PROTOCOL — must match juniper-cascor server)
# ---------------------------------------------------------------------------
# Mirrors juniper-cascor/src/api/workers/protocol.py::MessageType plus the
# server-only `connection_established` and `registration_ack`/`result_ack`
# acknowledgement strings emitted by the worker_stream endpoint.


MSG_TYPE_CONNECTION_ESTABLISHED: Final[str] = WorkerMessageType.CONNECTION_ESTABLISHED.value
MSG_TYPE_REGISTER: Final[str] = WorkerMessageType.REGISTER.value
MSG_TYPE_REGISTRATION_ACK: Final[str] = WorkerMessageType.REGISTRATION_ACK.value
MSG_TYPE_HEARTBEAT: Final[str] = WorkerMessageType.HEARTBEAT.value
MSG_TYPE_TASK_ASSIGN: Final[str] = WorkerMessageType.TASK_ASSIGN.value
MSG_TYPE_TASK_RESULT: Final[str] = WorkerMessageType.TASK_RESULT.value
MSG_TYPE_RESULT_ACK: Final[str] = WorkerMessageType.RESULT_ACK.value
MSG_TYPE_TOKEN_REFRESH: Final[str] = WorkerMessageType.TOKEN_REFRESH.value  # nosec B105 — protocol message type, not a password
MSG_TYPE_ERROR: Final[str] = WorkerMessageType.ERROR.value

# ---------------------------------------------------------------------------
# Activation Function Names
# ---------------------------------------------------------------------------
# These string identifiers map to (function, derivative) tuples in
# task_executor._get_activation_function and must match the names recognized
# by the cascor CandidateUnit.

ACTIVATION_SIGMOID: Final[str] = "sigmoid"
ACTIVATION_TANH: Final[str] = "tanh"
ACTIVATION_RELU: Final[str] = "relu"

# Default activation used when an unrecognized name is supplied.
DEFAULT_ACTIVATION: Final[str] = ACTIVATION_SIGMOID

# ---------------------------------------------------------------------------
# Training Hyperparameter Defaults
# ---------------------------------------------------------------------------
# Used as fallback values for training_params.get(...) lookups in
# task_executor.execute_training_task. These represent the worker's
# defaults when the server does not include the field — server-supplied
# values always take precedence.

DEFAULT_TRAINING_EPOCHS: Final[int] = 200
DEFAULT_LEARNING_RATE: Final[float] = 0.01
DEFAULT_DISPLAY_FREQUENCY: Final[int] = 100
DEFAULT_RANDOM_VALUE_SCALE: Final[float] = 1.0
DEFAULT_RANDOM_MAX_VALUE: Final[float] = 1.0
DEFAULT_SEQUENCE_MAX_VALUE: Final[float] = 1.0

# candidate_weight_selection (juniper-cascor's design note 2026-12-24 §11.6): which weights a trained candidate
# keeps. One string names the training_params entry the server sends, the result field in which the worker
# reports the rule it applied, and the registration capability listing the rules it honors.
WEIGHT_SELECTION_KEY: Final[str] = "candidate_weight_selection"
# A server that does not send the key predates the setting and expects the last weights, as a cascor snapshot
# without the key restores them.
DEFAULT_WEIGHT_SELECTION: Final[str] = "last"
# The rules this worker honors when its juniper-cascor-model's CandidateUnit takes the setting; one that does not
# (juniper-cascor-model 0.1.x) always keeps the last weights.
WEIGHT_SELECTIONS: Final[tuple[str, ...]] = ("last", "best")

# The candidate early-stopping controls (juniper-cascor's design note 2026-12-24 §11.7): each training_params entry the
# server sends, mapped to the CandidateUnit argument that applies it. A worker reports each value it applied under the
# same key, and lists the keys it applies in the registration capability CANDIDATE_CONTROLS_KEY. A server that sends
# none predates them; the unit then applies its own defaults, which is what such a server expects.
CANDIDATE_CONTROLS: Final[dict[str, str]] = {
    "candidate_patience": "CandidateUnit__patience",
    "candidate_convergence_threshold": "CandidateUnit__convergence_threshold",
}
CANDIDATE_CONTROLS_KEY: Final[str] = "candidate_controls"

# The level names a CandidateUnit's logger knows (juniper-cascor-model 0.3.0), lowest first; one is passed as
# CandidateUnit__log_level_name. A candidate logs at the worker's own effective level, whichever route set it. A level
# with no name here (AUDIT, or a number between two table levels) becomes the next one above it, so a candidate never
# logs more than its host asked for.
CANDIDATE_UNIT_LOG_LEVELS: Final[tuple[str, ...]] = ("TRACE", "VERBOSE", "DEBUG", "INFO", "STATUS", "WARNING", "ERROR", "CRITICAL", "FATAL")

# ---------------------------------------------------------------------------
# WebSocket Connection
# ---------------------------------------------------------------------------

# WebSocket protocol state name reported as "OPEN" when the connection is up.
WEBSOCKET_STATE_OPEN: Final[str] = "OPEN"

# Header name used to authenticate the worker with the cascor server.
AUTH_HEADER_NAME: Final[str] = "X-API-Key"  # nosec B105 — header name, not a password

# WebSocket URL scheme prefixes accepted by the worker.
WS_SCHEME_INSECURE: Final[str] = "ws://"
WS_SCHEME_SECURE: Final[str] = "wss://"
VALID_WS_SCHEMES: Final[tuple[str, ...]] = (WS_SCHEME_INSECURE, WS_SCHEME_SECURE)

# ---------------------------------------------------------------------------
# Configuration Defaults — Single Source of Truth
# ---------------------------------------------------------------------------
# These defaults were previously duplicated across config.py, cli.py, and the
# WorkerConfig.from_env environment variable defaults. Centralizing them here
# eliminates the 3-way duplication.

# Heartbeat / reconnect timing
DEFAULT_HEARTBEAT_INTERVAL: Final[float] = 10.0
DEFAULT_RECONNECT_BACKOFF_BASE: Final[float] = 1.0
DEFAULT_RECONNECT_BACKOFF_MAX: Final[float] = 60.0

# METRICS-MON R1.3 / seed-04: HTTP health server defaults.
# Bound to localhost by default; operators set CASCOR_WORKER_HEALTH_BIND=0.0.0.0
# explicitly when running under k8s with httpGet probes.
DEFAULT_HEALTH_PORT: Final[int] = 8210
DEFAULT_HEALTH_BIND: Final[str] = "127.0.0.1"
# Liveness tick budget. The tick is purely in-process (consults
# WS-connection-state + counter timestamp) and 250 ms catches event-loop
# stalls that the WS-level heartbeat cannot.
LIVENESS_TICK_BUDGET_MS: Final[int] = 250
# Read timeout for incoming HTTP request bytes; bounds malformed-request DoS.
HEALTH_REQUEST_READ_TIMEOUT_S: Final[float] = 2.0
# Cap on accepted request bytes — covers method line + headers; a real
# probe request is < 200 bytes.
HEALTH_REQUEST_MAX_BYTES: Final[int] = 4096

# Per-task training timeout (seconds). 1 hour by default.
DEFAULT_TASK_TIMEOUT: Final[float] = 3600.0

# Legacy BaseManager mode defaults
DEFAULT_MANAGER_HOST: Final[str] = "127.0.0.1"
DEFAULT_MANAGER_PORT: Final[int] = 50000
DEFAULT_NUM_WORKERS: Final[int] = 1
DEFAULT_TASK_QUEUE_TIMEOUT: Final[float] = 5.0
DEFAULT_STOP_TIMEOUT: Final[int] = 10
DEFAULT_MP_CONTEXT: Final[str] = "forkserver"

# Allowed multiprocessing start methods for the legacy manager.
MP_CONTEXT_FORKSERVER: Final[str] = "forkserver"
MP_CONTEXT_SPAWN: Final[str] = "spawn"
MP_CONTEXT_FORK: Final[str] = "fork"
VALID_MP_CONTEXTS: Final[tuple[str, ...]] = (
    MP_CONTEXT_FORKSERVER,
    MP_CONTEXT_SPAWN,
    MP_CONTEXT_FORK,
)

# Logging. The CLI sets logging up through juniper-logging, which resolves every setting (level, mode, format, console,
# directory, file) through its eight layers. LOG_APP is the application's name there: it makes the variables
# JUNIPER_CASCOR_WORKER_LOG_<PARAM>, the custom-mode directory $XDG_STATE_HOME/juniper/cascor-worker/logs and the file
# cascor-worker.<pid>.log. DEFAULT_LOG_LEVEL is the application constant, the layer below both environment layers.
LOG_APP: Final[str] = "cascor-worker"
DEFAULT_LOG_LEVEL: Final[str] = "INFO"

# ---------------------------------------------------------------------------
# Environment Variable Names — CFG-06 (juniper-ml v7 §20)
# ---------------------------------------------------------------------------
# Single source of truth for env-var names. As of CFG-06 (juniper-cascor-
# worker 0.4.0) every env var has a canonical ``JUNIPER_CASCOR_WORKER_*``
# name and a legacy ``CASCOR_*`` (or ``CASCOR_WORKER_*``) alias. Reads must
# go through :func:`juniper_config_tools.env_with_legacy_alias` (production
# path) or the local ``_resolve`` adapter in :mod:`config` (test-injection
# path) so the deprecation warning fires consistently. ``cli.py`` follows
# the same rule. The 15 canonical/legacy pairs below are the canonical
# table; consumers reference both by symbol — never by string literal.

# Canonical (new) — JUNIPER_CASCOR_WORKER_* prefix, ecosystem convention.
ENV_SERVER_URL: Final[str] = "JUNIPER_CASCOR_WORKER_SERVER_URL"
ENV_AUTH_TOKEN: Final[str] = "JUNIPER_CASCOR_WORKER_AUTH_TOKEN"  # nosec B105 — env var name
ENV_HEARTBEAT_INTERVAL: Final[str] = "JUNIPER_CASCOR_WORKER_HEARTBEAT_INTERVAL"
ENV_HEALTH_PORT: Final[str] = "JUNIPER_CASCOR_WORKER_HEALTH_PORT"
ENV_HEALTH_BIND: Final[str] = "JUNIPER_CASCOR_WORKER_HEALTH_BIND"
ENV_TASK_TIMEOUT: Final[str] = "JUNIPER_CASCOR_WORKER_TASK_TIMEOUT"
ENV_TLS_CERT: Final[str] = "JUNIPER_CASCOR_WORKER_TLS_CERT"
ENV_TLS_KEY: Final[str] = "JUNIPER_CASCOR_WORKER_TLS_KEY"
ENV_TLS_CA: Final[str] = "JUNIPER_CASCOR_WORKER_TLS_CA"
ENV_MANAGER_HOST: Final[str] = "JUNIPER_CASCOR_WORKER_MANAGER_HOST"
ENV_MANAGER_PORT: Final[str] = "JUNIPER_CASCOR_WORKER_MANAGER_PORT"
ENV_AUTHKEY: Final[str] = "JUNIPER_CASCOR_WORKER_AUTHKEY"  # nosec B105 — env var name
ENV_NUM_WORKERS: Final[str] = "JUNIPER_CASCOR_WORKER_NUM_WORKERS"
ENV_MP_CONTEXT: Final[str] = "JUNIPER_CASCOR_WORKER_MP_CONTEXT"

# Legacy aliases — bare ``CASCOR_*`` (predating the ecosystem convention)
# and partial-scope ``CASCOR_WORKER_*`` for the two HEALTH_* vars added
# later under METRICS-MON R1.3 / seed-04. Setting any LEGACY_ENV_* var
# emits a :class:`DeprecationWarning` naming both old and canonical names.
# AUTH_TOKEN has TWO legacy aliases (``CASCOR_AUTH_TOKEN`` +
# ``CASCOR_API_KEY``) — preserves the dual-legacy fallback from
# pre-CFG-06 config.py / cli.py.
LEGACY_ENV_SERVER_URL: Final[str] = "CASCOR_SERVER_URL"
LEGACY_ENV_AUTH_TOKEN: Final[str] = "CASCOR_AUTH_TOKEN"  # nosec B105 — env var name
LEGACY_ENV_API_KEY: Final[str] = "CASCOR_API_KEY"  # nosec B105 — second legacy alias for ENV_AUTH_TOKEN
LEGACY_ENV_HEARTBEAT_INTERVAL: Final[str] = "CASCOR_HEARTBEAT_INTERVAL"
LEGACY_ENV_HEALTH_PORT: Final[str] = "CASCOR_WORKER_HEALTH_PORT"
LEGACY_ENV_HEALTH_BIND: Final[str] = "CASCOR_WORKER_HEALTH_BIND"
LEGACY_ENV_TASK_TIMEOUT: Final[str] = "CASCOR_TASK_TIMEOUT"
LEGACY_ENV_TLS_CERT: Final[str] = "CASCOR_TLS_CERT"
LEGACY_ENV_TLS_KEY: Final[str] = "CASCOR_TLS_KEY"
LEGACY_ENV_TLS_CA: Final[str] = "CASCOR_TLS_CA"
LEGACY_ENV_MANAGER_HOST: Final[str] = "CASCOR_MANAGER_HOST"
LEGACY_ENV_MANAGER_PORT: Final[str] = "CASCOR_MANAGER_PORT"
LEGACY_ENV_AUTHKEY: Final[str] = "CASCOR_AUTHKEY"  # nosec B105 — env var name
LEGACY_ENV_NUM_WORKERS: Final[str] = "CASCOR_NUM_WORKERS"
LEGACY_ENV_MP_CONTEXT: Final[str] = "CASCOR_MP_CONTEXT"

# ---------------------------------------------------------------------------
# Validation Bounds
# ---------------------------------------------------------------------------

# Inclusive port range for the legacy BaseManager port validator.
MIN_PORT: Final[int] = 1
MAX_PORT: Final[int] = 65535

# Minimum allowed worker count for the legacy mode.
MIN_NUM_WORKERS: Final[int] = 1

# ---------------------------------------------------------------------------
# Error Handling / Diagnostics
# ---------------------------------------------------------------------------

# Maximum number of characters of an invalid JSON message logged for diagnostics.
MAX_JSON_ERROR_PREVIEW_LENGTH: Final[int] = 200

# Fallback denominator value used in the task_result emitted on timeout.
DEFAULT_DENOMINATOR: Final[float] = 1.0

# Sentinel "no best correlation index" value emitted in failure paths.
NO_BEST_CORR_IDX: Final[int] = -1

# Sentinel "no epochs completed" value emitted in failure paths.
NO_EPOCHS_COMPLETED: Final[int] = 0

# Default initial correlation when no training has occurred.
DEFAULT_CORRELATION: Final[float] = 0.0

# Default initial numerator when no training has occurred.
DEFAULT_NUMERATOR: Final[float] = 0.0

# ---------------------------------------------------------------------------
# Binary Frame Encoding
# ---------------------------------------------------------------------------
# Constants for the BinaryFrame encode/decode helpers in worker.py. Mirrors
# the canonical definitions in juniper-cascor's protocol.BinaryFrame.

# Encoding for dtype strings stored in binary frame headers.
BINARY_FRAME_DTYPE_ENCODING: Final[str] = "utf-8"

# struct format characters used by the binary frame header.
BINARY_FRAME_HEADER_LENGTH_FORMAT: Final[str] = "<I"
BINARY_FRAME_HEADER_LENGTH_BYTES: Final[int] = 4
