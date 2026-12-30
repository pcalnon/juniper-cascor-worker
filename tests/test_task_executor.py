"""Tests for task_executor.execute_training_task."""

import logging
import sys
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import torch

from juniper_cascor_worker.task_executor import execute_training_task


def _make_candidate_data():
    """Return minimal candidate_data for testing."""
    return {
        "input_size": 3,
        "activation_name": "sigmoid",
        "random_value_scale": 1.0,
        "candidate_uuid": "test-uuid-001",
        "candidate_seed": 42,
        "candidate_index": 0,
        "random_max_value": 1.0,
        "sequence_max_value": 1.0,
    }


def _make_training_params():
    """Return minimal training_params for testing."""
    return {
        "epochs": 100,
        "learning_rate": 0.01,
        "display_frequency": 50,
    }


def _make_tensors():
    """Return minimal tensors dict for testing."""
    return {
        "candidate_input": np.random.randn(10, 3).astype(np.float32),
        "residual_error": np.random.randn(10, 1).astype(np.float32),
    }


def _make_mock_training_result(correlation=0.85, success=True, epochs_completed=100):
    """Create a mock training result with all expected fields."""
    result = MagicMock()
    result.correlation = correlation
    result.all_correlations = [0.1, 0.5, correlation]
    result.numerator = 0.85
    result.denominator = 1.0
    result.best_corr_idx = 2
    result.norm_output = torch.randn(10, 1)
    result.norm_error = torch.randn(10, 1)
    result.success = success
    result.epochs_completed = epochs_completed
    return result


def _make_mock_candidate_unit(training_result=None):
    """Create a mock CandidateUnit class and instance."""
    if training_result is None:
        training_result = _make_mock_training_result()

    mock_instance = MagicMock()
    mock_instance.train_detailed.return_value = training_result
    mock_instance.weights = torch.nn.Parameter(torch.randn(3))
    mock_instance.bias = torch.nn.Parameter(torch.tensor([0.5]))
    mock_instance.clear_display_progress = MagicMock()
    mock_instance.clear_display_status = MagicMock()

    mock_cls = MagicMock(return_value=mock_instance)
    return mock_cls, mock_instance


@pytest.mark.unit
class TestSuccessfulTraining:
    def test_successful_training(self):
        """Mock CandidateUnit.train_detailed to return a result with correlation=0.85."""
        mock_cls, mock_instance = _make_mock_candidate_unit()
        mock_module = MagicMock()
        mock_module.CandidateUnit = mock_cls

        candidate_data = _make_candidate_data()
        training_params = _make_training_params()
        tensors = _make_tensors()

        with patch.dict(sys.modules, {"candidate_unit": MagicMock(), "candidate_unit.candidate_unit": mock_module}):
            result_dict, tensor_dict = execute_training_task(candidate_data, training_params, tensors)

        # Verify result_dict fields
        assert result_dict["candidate_id"] == 0
        assert result_dict["candidate_uuid"] == "test-uuid-001"
        assert result_dict["correlation"] == pytest.approx(0.85)
        assert result_dict["success"] is True
        assert result_dict["epochs_completed"] == 100
        assert result_dict["activation_name"] == "sigmoid"
        assert result_dict["error_message"] is None
        assert isinstance(result_dict["all_correlations"], list)
        assert result_dict["numerator"] == pytest.approx(0.85)
        assert result_dict["denominator"] == pytest.approx(1.0)
        assert result_dict["best_corr_idx"] == 2

        # Verify tensor_dict has weights and bias
        assert "weights" in tensor_dict
        assert "bias" in tensor_dict

        # Verify CandidateUnit was instantiated and trained
        mock_cls.assert_called_once()
        mock_instance.train_detailed.assert_called_once()
        mock_instance.clear_display_progress.assert_called_once()
        mock_instance.clear_display_status.assert_called_once()


@pytest.mark.unit
class TestTrainingFailure:
    def test_training_failure_returns_error(self):
        """Mock train_detailed to raise. Verify success=False, error_message set."""
        mock_instance = MagicMock()
        mock_instance.train_detailed.side_effect = RuntimeError("CUDA out of memory")
        mock_cls = MagicMock(return_value=mock_instance)
        mock_module = MagicMock()
        mock_module.CandidateUnit = mock_cls

        candidate_data = _make_candidate_data()
        training_params = _make_training_params()
        tensors = _make_tensors()

        with patch.dict(sys.modules, {"candidate_unit": MagicMock(), "candidate_unit.candidate_unit": mock_module}):
            result_dict, tensor_dict = execute_training_task(candidate_data, training_params, tensors)

        assert result_dict["success"] is False
        assert "CUDA out of memory" in result_dict["error_message"]
        assert result_dict["correlation"] == 0.0
        assert result_dict["epochs_completed"] == 0
        assert tensor_dict == {}


@pytest.mark.unit
class TestImportError:
    def test_import_error_raises(self):
        """Mock the import to fail. Verify ImportError raised."""
        candidate_data = _make_candidate_data()
        training_params = _make_training_params()
        tensors = _make_tensors()

        with patch.dict(sys.modules, {"candidate_unit": None, "candidate_unit.candidate_unit": None}):
            # CW-05: candidate_unit now ships in the juniper-cascor-model dependency, so the
            # import-failure message points at the missing package rather than --cascor-path.
            with pytest.raises(ImportError, match="juniper-cascor-model"):
                execute_training_task(candidate_data, training_params, tensors)


@pytest.mark.unit
class TestTensorConversion:
    def test_tensor_conversion_numpy_to_torch(self):
        """Verify input tensors are passed as torch.Tensor to train_detailed."""
        mock_cls, mock_instance = _make_mock_candidate_unit()
        mock_module = MagicMock()
        mock_module.CandidateUnit = mock_cls

        candidate_data = _make_candidate_data()
        training_params = _make_training_params()
        tensors = _make_tensors()

        with patch.dict(sys.modules, {"candidate_unit": MagicMock(), "candidate_unit.candidate_unit": mock_module}):
            execute_training_task(candidate_data, training_params, tensors)

        # Verify that train_detailed received torch.Tensor arguments
        call_kwargs = mock_instance.train_detailed.call_args
        assert isinstance(call_kwargs.kwargs["x"], torch.Tensor)
        assert isinstance(call_kwargs.kwargs["residual_error"], torch.Tensor)
        assert call_kwargs.kwargs["x"].dtype == torch.float32
        assert call_kwargs.kwargs["residual_error"].dtype == torch.float32

    def test_result_tensors_are_numpy_float32(self):
        """Verify output tensors are numpy float32."""
        mock_cls, mock_instance = _make_mock_candidate_unit()
        mock_module = MagicMock()
        mock_module.CandidateUnit = mock_cls

        candidate_data = _make_candidate_data()
        training_params = _make_training_params()
        tensors = _make_tensors()

        with patch.dict(sys.modules, {"candidate_unit": MagicMock(), "candidate_unit.candidate_unit": mock_module}):
            result_dict, tensor_dict = execute_training_task(candidate_data, training_params, tensors)

        for name, arr in tensor_dict.items():
            assert isinstance(arr, np.ndarray), f"Tensor '{name}' is not a numpy array"
            assert arr.dtype == np.float32, f"Tensor '{name}' dtype is {arr.dtype}, expected float32"


@pytest.mark.unit
class TestWireParameterCoercion:
    def test_wire_float_integer_bounds_are_passed_to_candidate_unit_as_ints(self):
        """Remote dispatch may serialize int-valued CandidateUnit params as
        floats; the worker must coerce them before construction.
        """
        mock_cls, _mock_instance = _make_mock_candidate_unit()
        mock_module = MagicMock()
        mock_module.CandidateUnit = mock_cls

        candidate_data = _make_candidate_data()
        candidate_data["random_max_value"] = 5.0
        candidate_data["sequence_max_value"] = 3.0

        with patch.dict(sys.modules, {"candidate_unit": MagicMock(), "candidate_unit.candidate_unit": mock_module}):
            execute_training_task(candidate_data, _make_training_params(), _make_tensors())

        kwargs = mock_cls.call_args.kwargs
        assert kwargs["CandidateUnit__random_max_value"] == 5
        assert type(kwargs["CandidateUnit__random_max_value"]) is int
        assert kwargs["CandidateUnit__sequence_max_value"] == 3
        assert type(kwargs["CandidateUnit__sequence_max_value"]) is int


# ---------------------------------------------------------------------------
# Result coercion + activation resolution.
# Per-file coverage rollout C-5 (juniper-ml
# notes/JUNIPER_ECOSYSTEM_PER_FILE_COVERAGE_ROLLOUT_SCOPING_2026-06-30.md):
# cover the tensor->list correlation coercion branch and the
# _get_activation_function lowercase-retry / unknown-name fallback so
# task_executor.py clears the ratified per-file statement bar.
# ---------------------------------------------------------------------------
@pytest.mark.unit
class TestResultCoercion:
    def test_tensor_all_correlations_coerced_to_float_list(self):
        """A tensor ``all_correlations`` is coerced to a plain float list for
        JSON serialization (covers the isinstance(...) branch)."""
        result = _make_mock_training_result()
        result.all_correlations = torch.tensor([0.1, 0.5, 0.85])
        mock_cls, _inst = _make_mock_candidate_unit(training_result=result)
        mock_module = MagicMock()
        mock_module.CandidateUnit = mock_cls

        with patch.dict(sys.modules, {"candidate_unit": MagicMock(), "candidate_unit.candidate_unit": mock_module}):
            result_dict, _tensor_dict = execute_training_task(_make_candidate_data(), _make_training_params(), _make_tensors())

        assert result_dict["all_correlations"] == pytest.approx([0.1, 0.5, 0.85])
        assert all(isinstance(c, float) for c in result_dict["all_correlations"])


@pytest.mark.unit
class TestActivationResolution:
    def test_known_activation_resolves(self):
        """An exact-key activation name resolves to a callable."""
        from juniper_cascor_worker.task_executor import _get_activation_function

        assert callable(_get_activation_function("sigmoid"))

    def test_uppercase_activation_resolves_via_lowercase_retry(self):
        """A non-exact-key name resolves through the lowercase fallback branch."""
        from juniper_cascor_worker.task_executor import _get_activation_function

        assert callable(_get_activation_function("SIGMOID"))

    def test_unknown_activation_falls_back_to_default(self):
        """An unrecognized activation warns and falls back to the default callable."""
        from juniper_cascor_worker.task_executor import _get_activation_function

        assert callable(_get_activation_function("NoSuchActivationXYZ"))


@pytest.mark.unit
class TestCandidateLogLevel:
    @pytest.mark.parametrize(("worker_level", "expected"), [(logging.WARNING, "WARNING"), (logging.DEBUG, "DEBUG"), (15, "INFO"), (1, "TRACE"), (5, "VERBOSE"), (22, "STATUS"), (25, "WARNING"), (60, "FATAL"), (70, "FATAL")])
    def test_candidate_logs_at_the_worker_level(self, worker_level, expected):
        """The candidate gets the worker's effective level; a level cascor cannot name (15, or AUDIT's 25) becomes the next one above it."""
        mock_cls, _inst = _make_mock_candidate_unit()
        mock_module = MagicMock()
        mock_module.CandidateUnit = mock_cls
        worker_logger = logging.getLogger("juniper_cascor_worker.task_executor")
        saved = worker_logger.level
        worker_logger.setLevel(worker_level)
        try:
            with patch.dict(sys.modules, {"candidate_unit": MagicMock(), "candidate_unit.candidate_unit": mock_module}):
                execute_training_task(_make_candidate_data(), _make_training_params(), _make_tensors())
        finally:
            worker_logger.setLevel(saved)

        assert mock_cls.call_args.kwargs["CandidateUnit__log_level_name"] == expected

    @pytest.mark.parametrize(("env", "flag", "expected"), [({"JUNIPER_CASCOR_WORKER_LOG_LEVEL": "error"}, None, "ERROR"), ({"JUNIPER_LOG_LEVEL": "STATUS"}, None, "STATUS"), ({"JUNIPER_CASCOR_WORKER_LOG_LEVEL": "ERROR"}, "VERBOSE", "VERBOSE"), ({}, None, "INFO")])
    def test_candidate_level_follows_every_route_that_sets_the_worker_level(self, monkeypatch, env, flag, expected):
        """The level the CLI's logging setup resolves, from a variable as well as from --log-level, is the candidate's (LR-36, LR-86)."""
        from juniper_cascor_worker.cli import configure_logging

        monkeypatch.setenv("JUNIPER_CASCOR_WORKER_LOG_MODE", "12factor")
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        configure_logging(flag)
        mock_cls, _inst = _make_mock_candidate_unit()
        mock_module = MagicMock()
        mock_module.CandidateUnit = mock_cls
        with patch.dict(sys.modules, {"candidate_unit": MagicMock(), "candidate_unit.candidate_unit": mock_module}):
            execute_training_task(_make_candidate_data(), _make_training_params(), _make_tensors())

        assert mock_cls.call_args.kwargs["CandidateUnit__log_level_name"] == expected


def _unit_class(instance, *, takes_selection):
    """A stand-in ``CandidateUnit`` class whose constructor does or does not take ``CandidateUnit__weight_selection``.

    ``juniper-cascor-model`` 0.1.x has no such parameter; the worker reads the constructor's signature to tell.
    Constructing it records the keyword arguments and returns ``instance``.
    """
    calls: list[dict] = []

    if takes_selection:

        class Unit:
            def __new__(cls, **kwargs):
                calls.append(kwargs)
                return instance

            def __init__(self, CandidateUnit__weight_selection="last", **kwargs):  # noqa: N803 - cascor's parameter name
                pass

    else:

        class Unit:  # type: ignore[no-redef]
            def __new__(cls, **kwargs):
                calls.append(kwargs)
                return instance

            def __init__(self, **kwargs):
                pass

    return Unit, calls


@pytest.mark.unit
class TestCandidateWeightSelection:
    """The worker applies the server's candidate_weight_selection and reports it (juniper-cascor design note 2026-12-24 §11.6)."""

    @pytest.mark.parametrize(
        "sent, takes_selection, passed, reported",
        [
            (None, True, "last", "last"),  # a server that sends no key predates the setting and expects the last weights
            ("best", True, "best", "best"),
            ("last", True, "last", "last"),
            (None, False, None, "last"),  # an old juniper-cascor-model keeps the last weights and takes no setting
            ("last", False, None, "last"),
        ],
    )
    def test_the_rule_is_passed_to_the_unit_explicitly_and_reported(self, sent, takes_selection, passed, reported):
        _, instance = _make_mock_candidate_unit()
        unit_class, calls = _unit_class(instance, takes_selection=takes_selection)
        params = _make_training_params() | ({} if sent is None else {"candidate_weight_selection": sent})

        with patch("juniper_cascor_worker.task_executor._get_candidate_unit_class", return_value=unit_class):
            result_dict, _ = execute_training_task(_make_candidate_data(), params, _make_tensors())

        assert result_dict["success"] is True
        assert calls[0].get("CandidateUnit__weight_selection") == passed
        assert ("CandidateUnit__weight_selection" in calls[0]) is takes_selection
        assert result_dict["candidate_weight_selection"] == reported

    def test_a_rule_the_model_cannot_apply_fails_the_task_and_reports_none(self):
        """Training by another rule would return weights the server did not ask for, so the task fails instead."""
        _, instance = _make_mock_candidate_unit()
        unit_class, calls = _unit_class(instance, takes_selection=False)

        with patch("juniper_cascor_worker.task_executor._get_candidate_unit_class", return_value=unit_class):
            result_dict, tensor_dict = execute_training_task(_make_candidate_data(), _make_training_params() | {"candidate_weight_selection": "best"}, _make_tensors())

        assert result_dict["success"] is False
        assert "candidate_weight_selection='best'" in result_dict["error_message"]
        assert "candidate_weight_selection" not in result_dict
        assert tensor_dict == {} and calls == []


def _controls_unit_class(instance, *, takes_controls):
    """A stand-in ``CandidateUnit`` class whose constructor does or does not take the two candidate control arguments.

    Constructing it records the keyword arguments and returns ``instance``.
    """
    calls: list[dict] = []

    if takes_controls:

        class Unit:
            def __new__(cls, **kwargs):
                calls.append(kwargs)
                return instance

            def __init__(self, CandidateUnit__patience=50, CandidateUnit__convergence_threshold=0.001, **kwargs):  # noqa: N803 - cascor's parameter names
                pass

    else:

        class Unit:  # type: ignore[no-redef]
            def __new__(cls, **kwargs):
                calls.append(kwargs)
                return instance

            def __init__(self, **kwargs):
                pass

    return Unit, calls


@pytest.mark.unit
class TestCandidateControls:
    """The worker applies the server's candidate_patience and candidate_convergence_threshold and reports them (juniper-cascor design note 2026-12-24 §11.7)."""

    def test_sent_controls_are_passed_to_the_unit_and_reported(self):
        _, instance = _make_mock_candidate_unit()
        unit_class, calls = _controls_unit_class(instance, takes_controls=True)
        params = _make_training_params() | {"candidate_patience": 7, "candidate_convergence_threshold": 0.25}

        with patch("juniper_cascor_worker.task_executor._get_candidate_unit_class", return_value=unit_class):
            result_dict, _ = execute_training_task(_make_candidate_data(), params, _make_tensors())

        assert result_dict["success"] is True
        assert calls[0]["CandidateUnit__patience"] == 7
        assert calls[0]["CandidateUnit__convergence_threshold"] == 0.25
        assert (result_dict["candidate_patience"], result_dict["candidate_convergence_threshold"]) == (7, 0.25)

    def test_controls_not_sent_are_left_to_the_unit_and_not_reported(self):
        """A server that predates the controls expects the unit's defaults, which the server reads from a result that reports none."""
        _, instance = _make_mock_candidate_unit()
        unit_class, calls = _controls_unit_class(instance, takes_controls=True)

        with patch("juniper_cascor_worker.task_executor._get_candidate_unit_class", return_value=unit_class):
            result_dict, _ = execute_training_task(_make_candidate_data(), _make_training_params(), _make_tensors())

        assert result_dict["success"] is True
        assert "CandidateUnit__patience" not in calls[0] and "CandidateUnit__convergence_threshold" not in calls[0]
        assert "candidate_patience" not in result_dict and "candidate_convergence_threshold" not in result_dict

    def test_controls_the_model_cannot_apply_fail_the_task(self):
        """Training with the unit's defaults would ignore what the server asked for, so the task fails and the server retrains it."""
        _, instance = _make_mock_candidate_unit()
        unit_class, calls = _controls_unit_class(instance, takes_controls=False)

        with patch("juniper_cascor_worker.task_executor._get_candidate_unit_class", return_value=unit_class):
            result_dict, tensor_dict = execute_training_task(_make_candidate_data(), _make_training_params() | {"candidate_patience": 7}, _make_tensors())

        assert result_dict["success"] is False
        assert "candidate_patience" in result_dict["error_message"]
        assert "candidate_patience" not in result_dict
        assert tensor_dict == {} and calls == []

    @pytest.mark.parametrize("takes_controls, advertised", [(True, ("candidate_patience", "candidate_convergence_threshold")), (False, ())])
    def test_the_keys_a_unit_applies_are_read_from_its_constructor(self, takes_controls, advertised):
        from juniper_cascor_worker.task_executor import supported_candidate_controls

        unit_class, _ = _controls_unit_class(MagicMock(), takes_controls=takes_controls)
        assert supported_candidate_controls(unit_class) == advertised
