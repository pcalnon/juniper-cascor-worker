"""Tests for the CLI entry point."""

import json
import logging
import os
import signal
import sys
from unittest.mock import AsyncMock, MagicMock, call, patch

import juniper_logging
import pytest

from juniper_cascor_worker.cli import main


class TestCLIMain:
    """Tests for the main() CLI function — legacy mode path."""

    @patch("juniper_cascor_worker.cli._run_legacy")
    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_main_default_args(self, mock_parse_args, mock_run_legacy):
        """Test main() with --legacy flag runs the legacy worker lifecycle."""
        mock_args = MagicMock()
        mock_args.legacy = True
        mock_args.log_level = "INFO"
        mock_args.cascor_path = None
        mock_parse_args.return_value = mock_args

        main()

        mock_run_legacy.assert_called_once_with(mock_args)

    @patch("juniper_cascor_worker.cli._run_legacy")
    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_main_with_cascor_path(self, mock_parse_args, mock_run_legacy):
        """Test main() with --cascor-path inserts the path into sys.path."""
        mock_args = MagicMock()
        mock_args.legacy = True
        mock_args.log_level = "DEBUG"
        mock_args.cascor_path = "/opt/cascor/src"
        mock_parse_args.return_value = mock_args

        with patch.object(sys, "path", new_callable=list) as mock_path:
            mock_path.extend(sys.path)
            main()
            assert "/opt/cascor/src" in mock_path

    @patch("juniper_cascor_worker.cli.signal.signal")
    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_main_config_values(self, mock_parse_args, mock_signal_fn):
        """Test that _run_legacy passes correct config values to WorkerConfig."""
        mock_args = MagicMock()
        mock_args.legacy = True
        mock_args.manager_host = "10.0.0.5"
        mock_args.manager_port = 9999
        mock_args.authkey = "mykey"
        mock_args.workers = 8
        mock_args.mp_context = "spawn"
        mock_args.log_level = "WARNING"
        mock_args.cascor_path = None
        mock_parse_args.return_value = mock_args

        with patch("juniper_cascor_worker.config.WorkerConfig.validate"), patch("juniper_cascor_worker.worker.CandidateTrainingWorker.__init__", return_value=None) as mock_init, patch("juniper_cascor_worker.worker.CandidateTrainingWorker.connect"), patch("juniper_cascor_worker.worker.CandidateTrainingWorker.start"), patch("juniper_cascor_worker.worker.CandidateTrainingWorker.disconnect"), patch("juniper_cascor_worker.cli.threading.Event") as mock_event_cls:
            mock_event = MagicMock()
            mock_event.wait.side_effect = KeyboardInterrupt
            mock_event_cls.return_value = mock_event

            main()

            # Verify CandidateTrainingWorker was constructed with a config
            mock_init.assert_called_once()
            config_arg = mock_init.call_args[0][0]
            assert config_arg.manager_host == "10.0.0.5"
            assert config_arg.manager_port == 9999
            assert config_arg.authkey == "mykey"
            assert config_arg.num_workers == 8
            assert config_arg.mp_context == "spawn"

    @patch("juniper_cascor_worker.cli.signal.signal")
    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_main_shutdown_via_flag(self, mock_parse_args, mock_signal_fn):
        """Test that the shutdown_event.wait completes and disconnect is called."""
        mock_args = MagicMock()
        mock_args.legacy = True
        mock_args.manager_host = "127.0.0.1"
        mock_args.manager_port = 50000
        mock_args.authkey = "juniper"
        mock_args.workers = 1
        mock_args.mp_context = "forkserver"
        mock_args.log_level = "INFO"
        mock_args.cascor_path = None
        mock_parse_args.return_value = mock_args

        with patch("juniper_cascor_worker.config.WorkerConfig.validate"), patch("juniper_cascor_worker.worker.CandidateTrainingWorker.__init__", return_value=None), patch("juniper_cascor_worker.worker.CandidateTrainingWorker.connect"), patch("juniper_cascor_worker.worker.CandidateTrainingWorker.start"), patch("juniper_cascor_worker.worker.CandidateTrainingWorker.disconnect") as mock_disconnect, patch("juniper_cascor_worker.cli.threading.Event") as mock_event_cls:
            mock_event = MagicMock()
            mock_event.wait.return_value = None  # Simulate shutdown_event being set
            mock_event_cls.return_value = mock_event

            main()

            mock_disconnect.assert_called_once()

    @patch("juniper_cascor_worker.cli.signal.signal")
    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_main_keyboard_interrupt_in_try(self, mock_parse_args, mock_signal_fn):
        """Test that KeyboardInterrupt during legacy mode is handled gracefully."""
        mock_args = MagicMock()
        mock_args.legacy = True
        mock_args.manager_host = "127.0.0.1"
        mock_args.manager_port = 50000
        mock_args.authkey = "juniper"
        mock_args.workers = 1
        mock_args.mp_context = "forkserver"
        mock_args.log_level = "INFO"
        mock_args.cascor_path = None
        mock_parse_args.return_value = mock_args

        with patch("juniper_cascor_worker.config.WorkerConfig.validate"), patch("juniper_cascor_worker.worker.CandidateTrainingWorker.__init__", return_value=None), patch("juniper_cascor_worker.worker.CandidateTrainingWorker.connect", side_effect=KeyboardInterrupt), patch("juniper_cascor_worker.worker.CandidateTrainingWorker.disconnect") as mock_disconnect:
            main()

            mock_disconnect.assert_called_once()


class TestCLISignalHandler:
    """Tests for the signal handler defined inside _run_legacy()."""

    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_signal_handler_first_call_sets_flag(self, mock_parse_args):
        """Test that first signal sets shutdown_event but doesn't exit."""
        mock_args = MagicMock()
        mock_args.legacy = True
        mock_args.manager_host = "127.0.0.1"
        mock_args.manager_port = 50000
        mock_args.authkey = "juniper"
        mock_args.workers = 1
        mock_args.mp_context = "forkserver"
        mock_args.log_level = "INFO"
        mock_args.cascor_path = None
        mock_parse_args.return_value = mock_args

        # Capture the signal handler that _run_legacy registers
        captured_handlers = {}

        def capture_signal(signum, handler):
            captured_handlers[signum] = handler

        with (
            patch("juniper_cascor_worker.cli.signal.signal", side_effect=capture_signal),
            patch("juniper_cascor_worker.config.WorkerConfig.validate"),
            patch("juniper_cascor_worker.worker.CandidateTrainingWorker.__init__", return_value=None),
            patch("juniper_cascor_worker.worker.CandidateTrainingWorker.connect"),
            patch("juniper_cascor_worker.worker.CandidateTrainingWorker.start"),
            patch("juniper_cascor_worker.worker.CandidateTrainingWorker.disconnect"),
            patch("juniper_cascor_worker.cli.threading.Event") as mock_event_cls,
        ):
            mock_event = MagicMock()
            mock_event.wait.return_value = None
            mock_event.is_set.return_value = False
            mock_event_cls.return_value = mock_event

            main()

        # Both SIGINT and SIGTERM should have handlers registered
        assert signal.SIGINT in captured_handlers
        assert signal.SIGTERM in captured_handlers

        # Call the handler once - should not raise SystemExit
        handler = captured_handlers[signal.SIGINT]
        handler(signal.SIGINT, None)  # First call sets flag

    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_signal_handler_second_call_exits(self, mock_parse_args):
        """Test that second signal call forces sys.exit(1)."""
        mock_args = MagicMock()
        mock_args.legacy = True
        mock_args.manager_host = "127.0.0.1"
        mock_args.manager_port = 50000
        mock_args.authkey = "juniper"
        mock_args.workers = 1
        mock_args.mp_context = "forkserver"
        mock_args.log_level = "INFO"
        mock_args.cascor_path = None
        mock_parse_args.return_value = mock_args

        captured_handlers = {}

        def capture_signal(signum, handler):
            captured_handlers[signum] = handler

        import threading

        real_event = threading.Event()

        with (
            patch("juniper_cascor_worker.cli.signal.signal", side_effect=capture_signal),
            patch("juniper_cascor_worker.config.WorkerConfig.validate"),
            patch("juniper_cascor_worker.worker.CandidateTrainingWorker.__init__", return_value=None),
            patch("juniper_cascor_worker.worker.CandidateTrainingWorker.connect"),
            patch("juniper_cascor_worker.worker.CandidateTrainingWorker.start"),
            patch("juniper_cascor_worker.worker.CandidateTrainingWorker.disconnect"),
            patch("juniper_cascor_worker.cli.threading.Event", return_value=real_event),
        ):
            # Pre-set the event so shutdown_event.wait() returns immediately
            real_event.set()

            main()

        # Reset the event so the handler can track state correctly
        real_event.clear()

        handler = captured_handlers[signal.SIGINT]
        # First call sets shutdown_event
        handler(signal.SIGINT, None)
        assert real_event.is_set()
        # Second call should force exit because is_set() is True
        with pytest.raises(SystemExit) as exc_info:
            handler(signal.SIGINT, None)
        assert exc_info.value.code == 1

    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_sigterm_handler_registered(self, mock_parse_args):
        """Test that SIGTERM handler is registered and works the same as SIGINT."""
        mock_args = MagicMock()
        mock_args.legacy = True
        mock_args.manager_host = "127.0.0.1"
        mock_args.manager_port = 50000
        mock_args.authkey = "juniper"
        mock_args.workers = 1
        mock_args.mp_context = "forkserver"
        mock_args.log_level = "INFO"
        mock_args.cascor_path = None
        mock_parse_args.return_value = mock_args

        captured_handlers = {}

        def capture_signal(signum, handler):
            captured_handlers[signum] = handler

        import threading

        real_event = threading.Event()

        with (
            patch("juniper_cascor_worker.cli.signal.signal", side_effect=capture_signal),
            patch("juniper_cascor_worker.config.WorkerConfig.validate"),
            patch("juniper_cascor_worker.worker.CandidateTrainingWorker.__init__", return_value=None),
            patch("juniper_cascor_worker.worker.CandidateTrainingWorker.connect"),
            patch("juniper_cascor_worker.worker.CandidateTrainingWorker.start"),
            patch("juniper_cascor_worker.worker.CandidateTrainingWorker.disconnect"),
            patch("juniper_cascor_worker.cli.threading.Event", return_value=real_event),
        ):
            real_event.set()  # So wait() returns immediately

            main()

        real_event.clear()

        handler = captured_handlers[signal.SIGTERM]
        handler(signal.SIGTERM, None)  # First call sets the event
        with pytest.raises(SystemExit):
            handler(signal.SIGTERM, None)  # Second call exits


class TestCLILogging:
    """Tests for logging configuration in main(): juniper-logging sets it up, the whole level table, every setting through the resolver."""

    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_logging_basicconfig_called(self, mock_parse_args):
        """main() configures the root logger once, at the requested level.

        Until logging plan PR 3.4 this pinned the ``logging.basicConfig`` call. The setup is now juniper-logging's
        ``configure``, so the test keeps its name and asserts the same thing of that call, and its effect.
        """
        mock_args = MagicMock()
        mock_args.legacy = True
        mock_args.manager_host = "127.0.0.1"
        mock_args.manager_port = 50000
        mock_args.authkey = "juniper"
        mock_args.workers = 1
        mock_args.mp_context = "forkserver"
        mock_args.log_level = "WARNING"
        mock_args.cascor_path = None
        mock_parse_args.return_value = mock_args

        with patch("juniper_cascor_worker.cli.juniper_logging.configure", wraps=juniper_logging.configure) as mock_configure, patch("juniper_cascor_worker.cli._run_legacy"):
            main()

        mock_configure.assert_called_once()
        assert mock_configure.call_args.args == ("cascor-worker",)
        assert mock_configure.call_args.kwargs["level"] == "WARNING"
        assert logging.getLogger().level == logging.WARNING

    @staticmethod
    def _main(monkeypatch, *argv):
        monkeypatch.setattr(sys, "argv", ["juniper-cascor-worker", *argv])
        with patch("juniper_cascor_worker.cli._run_websocket"):
            main()

    @pytest.mark.parametrize("name", list(juniper_logging.LEVELS))
    def test_log_level_takes_every_table_name_in_any_case(self, monkeypatch, name):
        monkeypatch.setenv("JUNIPER_CASCOR_WORKER_LOG_MODE", "12factor")
        self._main(monkeypatch, "--log-level", name.lower())
        assert logging.getLogger().level == juniper_logging.LEVELS[name]

    @pytest.mark.parametrize("value", ["WARN", "NOTSET", "20", ""])
    def test_an_unknown_log_level_is_refused(self, monkeypatch, capsys, value):
        before = logging.getLogger().level
        with pytest.raises(SystemExit) as excinfo:
            self._main(monkeypatch, "--log-level", value)
        assert excinfo.value.code == 2
        assert "unknown log level name" in capsys.readouterr().err
        assert logging.getLogger().level == before

    @pytest.mark.parametrize(
        ("env", "argv", "expected"),
        [
            pytest.param({}, (), "INFO", id="default"),
            pytest.param({"JUNIPER_CASCOR_WORKER_LOG_LEVEL": "error"}, (), "ERROR", id="app-variable"),
            pytest.param({"JUNIPER_LOG_LEVEL": "TRACE"}, (), "TRACE", id="project-variable"),
            pytest.param({"JUNIPER_CASCOR_WORKER_LOG_LEVEL": "STATUS", "JUNIPER_LOG_LEVEL": "TRACE"}, (), "STATUS", id="app-over-project"),
            pytest.param({"JUNIPER_CASCOR_WORKER_LOG_LEVEL": "ERROR", "JUNIPER_LOG_LEVEL": "ERROR"}, ("--log-level", "DEBUG"), "DEBUG", id="flag-over-both"),
        ],
    )
    def test_the_level_comes_from_the_flag_then_the_environment(self, monkeypatch, env, argv, expected):
        monkeypatch.setenv("JUNIPER_CASCOR_WORKER_LOG_MODE", "12factor")
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        self._main(monkeypatch, *argv)
        assert logging.getLogger().level == juniper_logging.LEVELS[expected]

    @pytest.mark.parametrize(("variable", "value"), [("JUNIPER_CASCOR_WORKER_LOG_LEVEL", "LOUD"), ("JUNIPER_LOG_LEVEL", "WARN"), ("JUNIPER_CASCOR_WORKER_LOG_MODE", "journal"), ("JUNIPER_CASCOR_WORKER_LOG_FORMAT", "xml")])
    def test_an_unknown_value_in_the_environment_stops_the_worker_and_names_its_variable(self, monkeypatch, capsys, variable, value):
        monkeypatch.setenv(variable, value)
        with pytest.raises(SystemExit) as excinfo:
            self._main(monkeypatch)
        assert excinfo.value.code == 2
        assert variable in capsys.readouterr().err

    def test_12factor_mode_writes_one_line_per_record_to_stdout_and_no_file(self, monkeypatch, capsys, tmp_path):
        monkeypatch.setenv("JUNIPER_CASCOR_WORKER_LOG_MODE", "12factor")
        monkeypatch.setenv("JUNIPER_CASCOR_WORKER_LOG_DIR", str(tmp_path / "logs"))
        self._main(monkeypatch)
        logging.getLogger("juniper_cascor_worker.worker").info("line one\nline two")
        out = capsys.readouterr().out
        assert [line for line in out.splitlines() if "line one" in line and "line two" in line], out
        assert "logging: mode=12factor format=text level=INFO" in out
        assert not (tmp_path / "logs").exists()

    def test_custom_mode_writes_the_process_file_in_the_directory_the_resolver_chose(self, monkeypatch, capsys, tmp_path):
        monkeypatch.setenv("JUNIPER_LOG_MODE", "custom")
        monkeypatch.setenv("JUNIPER_CASCOR_WORKER_LOG_DIR", str(tmp_path / "logs"))
        self._main(monkeypatch, "--log-level", "debug")
        logging.getLogger("juniper_cascor_worker.worker").debug("a debug record")
        log_file = tmp_path / "logs" / f"cascor-worker.{os.getpid()}.log"
        assert "a debug record" in log_file.read_text()
        assert "a debug record" in capsys.readouterr().out

    def test_custom_mode_defaults_to_the_application_directory(self, monkeypatch, tmp_path):
        """With no directory set anywhere, the file goes to juniper-logging's default for ``cascor-worker`` (moved under tmp_path by conftest)."""
        monkeypatch.setenv("JUNIPER_CASCOR_WORKER_LOG_MODE", "custom")
        self._main(monkeypatch)
        assert (tmp_path / "default-logs" / f"cascor-worker.{os.getpid()}.log").is_file()
        assert juniper_logging.default_log_dir("cascor-worker", platform="linux", environ={"HOME": "/home/u"}).as_posix() == "/home/u/.local/state/juniper/cascor-worker/logs"

    def test_json_format_emits_one_object_per_record(self, monkeypatch, capsys):
        monkeypatch.setenv("JUNIPER_CASCOR_WORKER_LOG_MODE", "12factor")
        monkeypatch.setenv("JUNIPER_CASCOR_WORKER_LOG_FORMAT", "json")
        self._main(monkeypatch)
        logging.getLogger("juniper_cascor_worker.worker").warning("a json record")
        records = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        assert any(record["message"] == "a json record" and record["level"] == "WARNING" for record in records), records


@pytest.mark.unit
class TestCLIWebSocketMode:
    """Tests for the WebSocket mode CLI path."""

    @patch("juniper_cascor_worker.cli._run_websocket")
    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_websocket_mode_default(self, mock_parse_args, mock_run_ws):
        """Without --legacy, WebSocket mode is used."""
        mock_args = MagicMock()
        mock_args.legacy = False
        mock_args.log_level = "INFO"
        mock_args.cascor_path = None
        mock_parse_args.return_value = mock_args

        main()

        mock_run_ws.assert_called_once_with(mock_args)

    @patch("juniper_cascor_worker.cli._run_legacy")
    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_legacy_mode_flag(self, mock_parse_args, mock_run_legacy):
        """With --legacy, legacy mode is used."""
        mock_args = MagicMock()
        mock_args.legacy = True
        mock_args.log_level = "INFO"
        mock_args.cascor_path = None
        mock_parse_args.return_value = mock_args

        main()

        mock_run_legacy.assert_called_once_with(mock_args)

    @patch("juniper_cascor_worker.cli.asyncio.run")
    @patch("juniper_cascor_worker.cli.signal.signal")
    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_server_url_arg(self, mock_parse_args, mock_signal_fn, mock_asyncio_run):
        """--server-url passed to config."""
        mock_args = MagicMock()
        mock_args.legacy = False
        mock_args.log_level = "INFO"
        mock_args.cascor_path = None
        mock_args.server_url = "ws://myhost:9999/ws/v1/workers"
        mock_args.auth_token = None
        mock_args.heartbeat_interval = 10.0
        mock_args.tls_cert = None
        mock_args.tls_key = None
        mock_args.tls_ca = None
        mock_parse_args.return_value = mock_args

        with patch("juniper_cascor_worker.config.WorkerConfig.validate"), patch("juniper_cascor_worker.worker.CascorWorkerAgent.__init__", return_value=None) as mock_init:
            main()

            # _run_websocket creates WorkerConfig with server_url from args
            # then passes it to CascorWorkerAgent — verify the agent was constructed
            mock_init.assert_called_once()
            config_arg = mock_init.call_args[0][0]
            assert config_arg.server_url == "ws://myhost:9999/ws/v1/workers"

    @patch("juniper_cascor_worker.cli.asyncio.run")
    @patch("juniper_cascor_worker.cli.signal.signal")
    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_auth_token_arg(self, mock_parse_args, mock_signal_fn, mock_asyncio_run):
        """--auth-token passed to config."""
        mock_args = MagicMock()
        mock_args.legacy = False
        mock_args.log_level = "INFO"
        mock_args.cascor_path = None
        mock_args.server_url = "ws://localhost:8200/ws/v1/workers"
        mock_args.auth_token = "my-secret-key"
        mock_args.heartbeat_interval = 10.0
        mock_args.tls_cert = None
        mock_args.tls_key = None
        mock_args.tls_ca = None
        mock_parse_args.return_value = mock_args

        with patch("juniper_cascor_worker.config.WorkerConfig.validate"), patch("juniper_cascor_worker.worker.CascorWorkerAgent.__init__", return_value=None) as mock_init:
            main()

            config_arg = mock_init.call_args[0][0]
            assert config_arg.auth_token == "my-secret-key"

    @patch("juniper_cascor_worker.cli._run_websocket")
    def test_api_key_cli_alias(self, mock_run_ws):
        """Legacy --api-key flag still maps to auth_token."""
        with patch.object(
            sys,
            "argv",
            ["juniper-cascor-worker", "--server-url", "ws://localhost:8200/ws/v1/workers", "--api-key", "legacy-key"],
        ):
            main()

        args = mock_run_ws.call_args[0][0]
        assert args.auth_token == "legacy-key"

    @patch("juniper_cascor_worker.cli.asyncio.run")
    @patch("juniper_cascor_worker.cli.signal.signal")
    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_api_key_env_fallback(self, mock_parse_args, mock_signal_fn, mock_asyncio_run):
        """Falls back to legacy CASCOR_API_KEY when canonical
        JUNIPER_CASCOR_WORKER_AUTH_TOKEN is unset. CFG-06: this test
        specifically validates the legacy alias still works;
        DeprecationWarning is expected and suppressed."""
        import warnings as _warnings

        mock_args = MagicMock()
        mock_args.legacy = False
        mock_args.log_level = "INFO"
        mock_args.cascor_path = None
        mock_args.server_url = "ws://localhost:8200/ws/v1/workers"
        mock_args.auth_token = None
        mock_args.heartbeat_interval = 10.0
        mock_args.tls_cert = None
        mock_args.tls_key = None
        mock_args.tls_ca = None
        mock_parse_args.return_value = mock_args

        with patch.dict("os.environ", {"CASCOR_API_KEY": "legacy-env-key"}, clear=True):
            with patch("juniper_cascor_worker.config.WorkerConfig.validate"), patch("juniper_cascor_worker.worker.CascorWorkerAgent.__init__", return_value=None) as mock_init:
                with _warnings.catch_warnings():
                    _warnings.simplefilter("ignore", DeprecationWarning)
                    main()

                config_arg = mock_init.call_args[0][0]
                assert config_arg.auth_token == "legacy-env-key"

    @patch("juniper_cascor_worker.cli._run_websocket")
    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_cascor_path_added_to_sys_path(self, mock_parse_args, mock_run_ws):
        """--cascor-path inserts into sys.path."""
        mock_args = MagicMock()
        mock_args.legacy = False
        mock_args.log_level = "INFO"
        mock_args.cascor_path = "/opt/juniper-cascor/src"
        mock_parse_args.return_value = mock_args

        with patch.object(sys, "path", new_callable=list) as mock_path:
            mock_path.extend(sys.path)
            main()
            assert "/opt/juniper-cascor/src" in mock_path

    @pytest.mark.parametrize(
        ("env", "expected_port", "expected_bind"),
        [
            pytest.param({}, 8210, "127.0.0.1", id="defaults"),
            pytest.param({"JUNIPER_CASCOR_WORKER_HEALTH_PORT": "18211", "JUNIPER_CASCOR_WORKER_HEALTH_BIND": "0.0.0.0"}, 18211, "0.0.0.0", id="canonical"),
            pytest.param({"CASCOR_WORKER_HEALTH_PORT": "18212", "CASCOR_WORKER_HEALTH_BIND": "::1"}, 18212, "::1", id="legacy"),
            pytest.param({"JUNIPER_CASCOR_WORKER_HEALTH_PORT": "18213", "CASCOR_WORKER_HEALTH_PORT": "18214"}, 18213, "127.0.0.1", id="canonical-wins"),
        ],
    )
    @patch("juniper_cascor_worker.cli.asyncio.run")
    @patch("juniper_cascor_worker.cli.signal.signal")
    @patch("juniper_cascor_worker.cli.argparse.ArgumentParser.parse_args")
    def test_health_port_and_bind_from_env(self, mock_parse_args, mock_signal_fn, mock_asyncio_run, env, expected_port, expected_bind):
        """The health server's port and bind come from the environment, as ``WorkerConfig.from_env`` reads them
        (juniper-cascor-worker#251: the CLI dropped both, so a second worker on one host collided on 8210)."""
        import warnings as _warnings

        mock_args = MagicMock()
        mock_args.legacy = False
        mock_args.log_level = "INFO"
        mock_args.cascor_path = None
        mock_args.server_url = "ws://localhost:8200/ws/v1/workers"
        mock_args.auth_token = None
        mock_args.heartbeat_interval = 10.0
        mock_args.task_timeout = 3600.0
        mock_args.tls_cert = None
        mock_args.tls_key = None
        mock_args.tls_ca = None
        mock_parse_args.return_value = mock_args

        with patch.dict("os.environ", env, clear=True):
            with patch("juniper_cascor_worker.worker.CascorWorkerAgent.__init__", return_value=None) as mock_init:
                with _warnings.catch_warnings():
                    _warnings.simplefilter("ignore", DeprecationWarning)
                    main()

                config_arg = mock_init.call_args[0][0]
                assert (config_arg.health_port, config_arg.health_bind) == (expected_port, expected_bind)
