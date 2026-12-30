"""CLI entry point for the JuniperCascor remote worker."""

import argparse
import asyncio
import logging
import signal
import sys
import threading
from typing import Any

import juniper_logging
from juniper_config_tools import env_with_legacy_alias

from juniper_cascor_worker.config import _resolve
from juniper_cascor_worker.constants import (
    DEFAULT_HEALTH_BIND,
    DEFAULT_HEALTH_PORT,
    DEFAULT_HEARTBEAT_INTERVAL,
    DEFAULT_LOG_LEVEL,
    DEFAULT_MANAGER_HOST,
    DEFAULT_MANAGER_PORT,
    DEFAULT_MP_CONTEXT,
    DEFAULT_NUM_WORKERS,
    DEFAULT_TASK_TIMEOUT,
    ENV_AUTH_TOKEN,
    ENV_AUTHKEY,
    ENV_HEALTH_BIND,
    ENV_HEALTH_PORT,
    ENV_SERVER_URL,
    ENV_TASK_TIMEOUT,
    LEGACY_ENV_API_KEY,
    LEGACY_ENV_AUTH_TOKEN,
    LEGACY_ENV_AUTHKEY,
    LEGACY_ENV_HEALTH_BIND,
    LEGACY_ENV_HEALTH_PORT,
    LEGACY_ENV_SERVER_URL,
    LEGACY_ENV_TASK_TIMEOUT,
    LOG_APP,
    VALID_MP_CONTEXTS,
)

# Retain the helper import even though every executable call site below now
# routes through ``_resolve`` (which handles ``_FILE``-suffix indirection in
# addition to legacy aliasing). Pinned by the CFG-06 lint that asserts
# ``cli.py`` does not regress to raw ``os.environ.get`` calls and that the
# canonical helper stays in the import surface.
_ = env_with_legacy_alias  # noqa: F841


def configure_logging(level: str | int | None = None, **settings: Any) -> juniper_logging.LoggingSetup:
    """Set the process's logging up through juniper-logging, on the root logger.

    Every setting (level, mode, format, console, directory, file) is decided by the highest of juniper-logging's eight
    layers that holds a value: ``level`` here (what ``--log-level`` passed) is the object layer, then come
    ``JUNIPER_CASCOR_WORKER_LOG_<PARAM>``, ``JUNIPER_LOG_<PARAM>``, the application constant (``DEFAULT_LOG_LEVEL``) and
    juniper-logging's own default. ``settings`` are ``juniper_logging.configure``'s other keyword arguments
    (``class_settings``, ``app_config``, ``project_config``, ``mode``, ``directory``, ...), for a program that hosts the
    agent itself. An unknown value raises ``ValueError`` naming where it was set.
    """
    return juniper_logging.configure(LOG_APP, level=level, app_constants={"level": DEFAULT_LOG_LEVEL}, **settings)


def _log_level(value: str) -> str:
    """``--log-level``'s type: a name of juniper-logging's level table, in any case. Anything else is an error."""
    try:
        return juniper_logging.level_name(juniper_logging.level_number(value))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def main() -> None:
    """Run the remote candidate training worker.

    Default mode: WebSocket-based CascorWorkerAgent.
    Legacy mode (``--legacy``): BaseManager-based CandidateTrainingWorker.
    """
    parser = argparse.ArgumentParser(
        prog="juniper-cascor-worker",
        description="Remote candidate training worker for JuniperCascor",
    )

    # Mode selection
    parser.add_argument("--legacy", action="store_true", help="Use legacy BaseManager worker (deprecated)")

    # WebSocket mode arguments
    parser.add_argument("--server-url", default=None, help="WebSocket server URL (e.g., ws://host:8200/ws/v1/workers)")
    # Keep --api-key as a compatibility alias for older deployments.
    parser.add_argument(
        "--auth-token",
        "--api-key",
        dest="auth_token",
        default=None,
        help="Auth token for X-API-Key authentication",
    )
    parser.add_argument("--heartbeat-interval", type=float, default=DEFAULT_HEARTBEAT_INTERVAL, help="Heartbeat interval in seconds (default: 10)")
    parser.add_argument("--tls-cert", default=None, help="Client certificate path (for mTLS)")
    parser.add_argument("--tls-key", default=None, help="Client key path (for mTLS)")
    parser.add_argument("--tls-ca", default=None, help="CA certificate path (for mTLS)")
    parser.add_argument("--task-timeout", type=float, default=DEFAULT_TASK_TIMEOUT, help="Maximum seconds for a single training task (default: 3600)")

    # Legacy mode arguments
    parser.add_argument("--manager-host", default=DEFAULT_MANAGER_HOST, help="[Legacy] Manager hostname (default: 127.0.0.1)")
    parser.add_argument("--manager-port", type=int, default=DEFAULT_MANAGER_PORT, help="[Legacy] Manager port (default: 50000)")
    parser.add_argument("--authkey", default=None, help="[Legacy] Authentication key")
    parser.add_argument("--workers", type=int, default=DEFAULT_NUM_WORKERS, help="[Legacy] Number of worker processes (default: 1)")
    parser.add_argument("--mp-context", default=DEFAULT_MP_CONTEXT, choices=list(VALID_MP_CONTEXTS), help="[Legacy] Multiprocessing context (default: forkserver)")

    # Shared arguments
    parser.add_argument(
        "--log-level",
        default=None,
        type=_log_level,
        metavar="LEVEL",
        help=f"Log level: {', '.join(juniper_logging.LEVELS)}, in any case (default: JUNIPER_CASCOR_WORKER_LOG_LEVEL, then JUNIPER_LOG_LEVEL, then {DEFAULT_LOG_LEVEL})",
    )
    parser.add_argument("--cascor-path", help="Path to CasCor src directory (added to sys.path)")

    args = parser.parse_args()

    try:
        configure_logging(args.log_level)
    except ValueError as exc:  # an unknown level, mode or format in the environment; the message names the variable
        parser.error(str(exc))

    if args.cascor_path:
        sys.path.insert(0, args.cascor_path)

    if args.legacy:
        _run_legacy(args)
    else:
        _run_websocket(args)


def _run_websocket(args: argparse.Namespace) -> None:
    """Run the WebSocket-based CascorWorkerAgent."""
    from juniper_cascor_worker.config import WorkerConfig
    from juniper_cascor_worker.worker import CascorWorkerAgent

    # CFG-06 + ``_FILE``-suffix indirection: route every env read through
    # ``_resolve`` so legacy ``CASCOR_*`` names emit a DeprecationWarning
    # naming both old + new vars, AND ``<NAME>_FILE`` (Docker secrets) is
    # honored. The pre-#94 cli.py used ``env_with_legacy_alias`` directly,
    # which has no ``_FILE`` support — that's why DEPLOY-09's
    # ``CASCOR_AUTH_TOKEN_FILE=/run/secrets/cascor_auth_token`` mount left
    # ``auth_token=""`` until the cli.py side was also patched.
    # ``ENV_AUTH_TOKEN`` has two legacy aliases (chain via ``or``).
    server_url = args.server_url or _resolve(None, ENV_SERVER_URL, LEGACY_ENV_SERVER_URL, "")
    auth_token = args.auth_token or _resolve(None, ENV_AUTH_TOKEN, LEGACY_ENV_AUTH_TOKEN) or _resolve(None, ENV_AUTH_TOKEN, LEGACY_ENV_API_KEY, "")

    task_timeout = args.task_timeout if args.task_timeout != DEFAULT_TASK_TIMEOUT else float(_resolve(None, ENV_TASK_TIMEOUT, LEGACY_ENV_TASK_TIMEOUT, str(DEFAULT_TASK_TIMEOUT)))

    config = WorkerConfig(
        server_url=server_url,
        auth_token=auth_token,
        heartbeat_interval=args.heartbeat_interval,
        task_timeout=task_timeout,
        tls_cert=args.tls_cert,
        tls_key=args.tls_key,
        tls_ca=args.tls_ca,
        health_port=int(_resolve(None, ENV_HEALTH_PORT, LEGACY_ENV_HEALTH_PORT, str(DEFAULT_HEALTH_PORT))),
        health_bind=_resolve(None, ENV_HEALTH_BIND, LEGACY_ENV_HEALTH_BIND, DEFAULT_HEALTH_BIND),
    )
    config.validate(legacy=False)

    agent = CascorWorkerAgent(config)

    # Cross-platform shutdown via threading.Event (replaces signal.pause)
    shutdown_event = threading.Event()

    def signal_handler(signum, frame):
        if shutdown_event.is_set():
            sys.exit(1)
        logging.getLogger(__name__).info("Shutdown requested (Ctrl+C again to force)")
        agent.stop()
        shutdown_event.set()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    logging.getLogger(__name__).info("Starting WebSocket worker — connecting to %s", config.server_url)

    try:
        asyncio.run(agent.run())
    except KeyboardInterrupt:
        pass

    logging.getLogger(__name__).info("Worker shut down.")


def _run_legacy(args: argparse.Namespace) -> None:
    """Run the legacy BaseManager-based CandidateTrainingWorker."""
    from juniper_cascor_worker.config import WorkerConfig
    from juniper_cascor_worker.worker import CandidateTrainingWorker

    authkey = args.authkey or _resolve(None, ENV_AUTHKEY, LEGACY_ENV_AUTHKEY, "")

    config = WorkerConfig(
        manager_host=args.manager_host,
        manager_port=args.manager_port,
        authkey=authkey,
        num_workers=args.workers,
        mp_context=args.mp_context,
    )
    config.validate(legacy=True)

    # Cross-platform shutdown via threading.Event (replaces signal.pause)
    shutdown_event = threading.Event()

    def signal_handler(signum, frame):
        if shutdown_event.is_set():
            sys.exit(1)
        shutdown_event.set()
        logging.getLogger(__name__).info("Shutdown requested (Ctrl+C again to force)")

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    worker = CandidateTrainingWorker(config)
    try:
        worker.connect()
        worker.start()
        logging.getLogger(__name__).info(
            "Worker running (%d processes) — connected to %s:%d. Press Ctrl+C to stop.",
            config.num_workers,
            config.manager_host,
            config.manager_port,
        )

        # Block until shutdown — cross-platform (no signal.pause)
        shutdown_event.wait()

    except KeyboardInterrupt:
        pass
    finally:
        worker.disconnect()
        logging.getLogger(__name__).info("Worker shut down.")


if __name__ == "__main__":
    main()
