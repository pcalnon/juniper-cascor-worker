"""Task execution engine for WebSocket-based candidate training.

Imports CandidateUnit from the cascor codebase (must be on sys.path)
and trains candidates using structured data received via the wire protocol.
Returns results as dicts + numpy tensors — no pickle involved.

CW-05 (Phase 4E, interim — Approach B):
    The CandidateUnit type is sourced via a runtime ``sys.path``-resolved
    import (``from candidate_unit.candidate_unit import CandidateUnit``).
    This is a known cross-repo coupling — see the roadmap's CW-05 entry. The
    canonical fix (Approach A) is to publish ``juniper-cascor-model`` as a
    proper PyPI package with the shared types so the worker can declare a
    pinned dependency. That work is deferred; in the meantime, all dynamic
    imports are routed through ``_get_candidate_unit_class`` so there is a
    single, well-documented integration seam.

CW-08 (Phase 4E):
    ``import torch`` was previously at module level. Importing torch costs
    2-5 s on first call and was paid up front whenever the worker process
    started, even if no task ever arrived. Torch is now imported lazily
    inside the functions that actually need it; once imported it is cached
    in ``sys.modules`` so subsequent calls are essentially free.
"""

import inspect
import logging
from typing import Any

import numpy as np
from juniper_logging import LEVELS

from juniper_cascor_worker.constants import CANDIDATE_CONTROLS, CANDIDATE_UNIT_LOG_LEVELS, DEFAULT_ACTIVATION, DEFAULT_CORRELATION, DEFAULT_DENOMINATOR, DEFAULT_DISPLAY_FREQUENCY, DEFAULT_LEARNING_RATE, DEFAULT_NUMERATOR, DEFAULT_RANDOM_MAX_VALUE, DEFAULT_RANDOM_VALUE_SCALE, DEFAULT_SEQUENCE_MAX_VALUE, DEFAULT_TRAINING_EPOCHS, DEFAULT_WEIGHT_SELECTION, NO_BEST_CORR_IDX, NO_EPOCHS_COMPLETED, WEIGHT_SELECTION_KEY, WEIGHT_SELECTIONS

logger = logging.getLogger(__name__)


def _get_candidate_unit_class() -> Any:
    """Resolve the cascor ``CandidateUnit`` class from the juniper-cascor-model package.

    CW-05 Approach A: the candidate-training core now ships as the ``juniper-cascor-model``
    dependency (which provides the top-level ``candidate_unit`` package), so this is a normal
    package import -- no ``--cascor-path`` flag or cascor source-tree mount is needed. Kept as
    a single helper so the (lazy, torch-pulling) import stays in one place.
    """
    try:
        from candidate_unit.candidate_unit import CandidateUnit
    except ImportError as exc:
        raise ImportError(f"CandidateUnit is not importable -- the 'juniper-cascor-model' dependency is missing or broken (it provides the top-level 'candidate_unit' package). Install or repair juniper-cascor-model. Original error: {exc}") from exc
    return CandidateUnit


def supported_weight_selections(candidate_unit_class: Any) -> tuple[str, ...]:
    """The candidate_weight_selection values a ``CandidateUnit`` class applies.

    Both, when its constructor takes ``CandidateUnit__weight_selection``; otherwise only ``"last"``, since a
    juniper-cascor-model that predates the setting keeps every candidate's last weights.
    """
    if "CandidateUnit__weight_selection" in inspect.signature(candidate_unit_class.__init__).parameters:
        return WEIGHT_SELECTIONS
    return (DEFAULT_WEIGHT_SELECTION,)


def supported_candidate_controls(candidate_unit_class: Any) -> tuple[str, ...]:
    """The candidate control keys (``candidate_patience``, ``candidate_convergence_threshold``) a ``CandidateUnit`` class applies.

    A key is applied when the constructor takes its argument; every juniper-cascor-model this worker accepts takes both.
    """
    parameters = inspect.signature(candidate_unit_class.__init__).parameters
    return tuple(key for key, argument in CANDIDATE_CONTROLS.items() if argument in parameters)


def execute_training_task(
    candidate_data: dict[str, Any],
    training_params: dict[str, Any],
    tensors: dict[str, np.ndarray],
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    """Execute a single candidate training task.

    Creates a CandidateUnit from the structured task data, trains it,
    and returns the result as a JSON-serializable dict + numpy tensors.

    Args:
        candidate_data: Candidate configuration from the server.
            Keys: input_size, activation_name, random_value_scale,
            candidate_uuid, candidate_seed, random_max_value, sequence_max_value.
        training_params: Training hyperparameters.
            Keys: epochs, learning_rate, display_frequency, candidate_weight_selection (absent means "last"),
            candidate_patience and candidate_convergence_threshold (absent means the unit's defaults).
        tensors: Training data tensors (numpy float32).
            Keys: candidate_input, y, residual_error.

    Returns:
        Tuple of (result_dict, tensor_dict) where result_dict contains
        JSON-serializable fields and tensor_dict contains numpy arrays.

    Raises:
        ImportError: If CandidateUnit is not importable (cascor not on sys.path).
    """
    # CW-08: lazy-load torch to keep worker process startup fast. The first
    # task pays the ~2-5s import cost; subsequent tasks hit the cache.
    import torch

    CandidateUnit = _get_candidate_unit_class()

    candidate_index = candidate_data.get("candidate_index", 0)
    candidate_uuid = candidate_data.get("candidate_uuid", "")
    # The candidate logs at the worker's own level, whichever route set it, so a worker at WARNING silences its INFO.
    worker_level = logger.getEffectiveLevel()
    candidate_log_level = next((name for name in CANDIDATE_UNIT_LOG_LEVELS if LEVELS[name] >= worker_level), CANDIDATE_UNIT_LOG_LEVELS[-1])

    try:
        # Which weights the candidate keeps. A rule this worker's juniper-cascor-model cannot apply fails the task
        # rather than training by another rule; the failure reports no rule, and the server retrains it.
        weight_selection = training_params.get(WEIGHT_SELECTION_KEY, DEFAULT_WEIGHT_SELECTION)
        supported = supported_weight_selections(CandidateUnit)
        if weight_selection not in supported:
            raise ValueError(f"{WEIGHT_SELECTION_KEY}={weight_selection!r} is not one this worker applies (it applies {list(supported)}; upgrade juniper-cascor-model)")
        # Passed explicitly, so the rule never depends on the installed CandidateUnit's own default.
        selection_kwargs = {"CandidateUnit__weight_selection": weight_selection} if supported == WEIGHT_SELECTIONS else {}
        # The candidate's early-stopping controls, under the same rule: one this worker cannot apply fails the task. A key
        # the server did not send is left to the unit's own default, the value such a server expects.
        controls = {key: training_params[key] for key in CANDIDATE_CONTROLS if key in training_params}
        unsupported_controls = sorted(set(controls) - set(supported_candidate_controls(CandidateUnit)))
        if unsupported_controls:
            raise ValueError(f"{unsupported_controls} are not candidate controls this worker applies (upgrade juniper-cascor-model)")
        controls_kwargs = {CANDIDATE_CONTROLS[key]: value for key, value in controls.items()}

        # Resolve activation function
        activation_fn = _get_activation_function(candidate_data.get("activation_name", DEFAULT_ACTIVATION))

        # Create CandidateUnit
        candidate = CandidateUnit(
            CandidateUnit__input_size=candidate_data["input_size"],
            CandidateUnit__activation_function=activation_fn,
            CandidateUnit__epochs=training_params.get("epochs", DEFAULT_TRAINING_EPOCHS),
            CandidateUnit__learning_rate=training_params.get("learning_rate", DEFAULT_LEARNING_RATE),
            CandidateUnit__display_frequency=training_params.get("display_frequency", DEFAULT_DISPLAY_FREQUENCY),
            CandidateUnit__random_seed=candidate_data.get("candidate_seed"),
            CandidateUnit__random_value_scale=candidate_data.get("random_value_scale", DEFAULT_RANDOM_VALUE_SCALE),
            # CW-05 gap #5: cascor's remote dispatch float()-coerces these int-valued params for
            # the wire, but CandidateUnit feeds them to random.randint()/range(); coerce back to
            # int so candidate training does not raise
            # "'float' object cannot be interpreted as an integer".
            CandidateUnit__random_max_value=int(candidate_data.get("random_max_value", DEFAULT_RANDOM_MAX_VALUE)),
            CandidateUnit__sequence_max_value=int(candidate_data.get("sequence_max_value", DEFAULT_SEQUENCE_MAX_VALUE)),
            CandidateUnit__uuid=candidate_uuid,
            CandidateUnit__candidate_index=candidate_index,
            CandidateUnit__log_level_name=candidate_log_level,
            **selection_kwargs,
            **controls_kwargs,
        )

        # Convert numpy tensors to torch
        candidate_input = torch.tensor(tensors["candidate_input"], dtype=torch.float32)
        residual_error = torch.tensor(tensors["residual_error"], dtype=torch.float32)

        # Train
        training_result = candidate.train_detailed(
            x=candidate_input,
            epochs=training_params.get("epochs", DEFAULT_TRAINING_EPOCHS),
            residual_error=residual_error,
            learning_rate=training_params.get("learning_rate", DEFAULT_LEARNING_RATE),
            display_frequency=training_params.get("display_frequency", DEFAULT_DISPLAY_FREQUENCY),
        )

        # Clear non-picklable display callbacks
        candidate.clear_display_progress()
        candidate.clear_display_status()

        # Extract result fields
        correlation = float(training_result.correlation) if training_result.correlation is not None else DEFAULT_CORRELATION
        all_correlations = training_result.all_correlations if training_result.all_correlations is not None else []
        if isinstance(all_correlations, (torch.Tensor, np.ndarray)):
            all_correlations = [float(c) for c in all_correlations]

        result_dict = {
            "candidate_id": candidate_index,
            "candidate_uuid": str(candidate_uuid),
            "correlation": correlation,
            "success": training_result.success if hasattr(training_result, "success") else True,
            "epochs_completed": training_result.epochs_completed if hasattr(training_result, "epochs_completed") else training_params.get("epochs", DEFAULT_TRAINING_EPOCHS),
            "activation_name": candidate_data.get("activation_name", DEFAULT_ACTIVATION),
            "all_correlations": all_correlations,
            "numerator": float(training_result.numerator) if hasattr(training_result, "numerator") and training_result.numerator is not None else DEFAULT_NUMERATOR,
            "denominator": float(training_result.denominator) if hasattr(training_result, "denominator") and training_result.denominator is not None else DEFAULT_DENOMINATOR,
            "best_corr_idx": int(training_result.best_corr_idx) if hasattr(training_result, "best_corr_idx") and training_result.best_corr_idx is not None else NO_BEST_CORR_IDX,
            "error_message": None,
            WEIGHT_SELECTION_KEY: weight_selection,
            **controls,
        }

        # Extract tensors — convert torch to numpy
        tensor_dict: dict[str, np.ndarray] = {}

        weights = candidate.weights if hasattr(candidate, "weights") else None
        if weights is not None:
            tensor_dict["weights"] = weights.detach().cpu().numpy().astype(np.float32)

        bias = candidate.bias if hasattr(candidate, "bias") else None
        if bias is not None:
            tensor_dict["bias"] = bias.detach().cpu().numpy().astype(np.float32)

        norm_output = training_result.norm_output if hasattr(training_result, "norm_output") and training_result.norm_output is not None else None
        if norm_output is not None:
            if isinstance(norm_output, torch.Tensor):
                norm_output = norm_output.detach().cpu().numpy()
            tensor_dict["norm_output"] = np.asarray(norm_output, dtype=np.float32)

        norm_error = training_result.norm_error if hasattr(training_result, "norm_error") and training_result.norm_error is not None else None
        if norm_error is not None:
            if isinstance(norm_error, torch.Tensor):
                norm_error = norm_error.detach().cpu().numpy()
            tensor_dict["norm_error"] = np.asarray(norm_error, dtype=np.float32)

        logger.info(
            "Task completed: candidate %d (uuid=%s) correlation=%.4f",
            candidate_index,
            candidate_uuid,
            correlation,
        )
        return result_dict, tensor_dict

    except Exception as e:
        logger.error("Training failed for candidate %d: %s", candidate_index, e)
        result_dict = {
            "candidate_id": candidate_index,
            "candidate_uuid": str(candidate_uuid),
            "correlation": DEFAULT_CORRELATION,
            "success": False,
            "epochs_completed": NO_EPOCHS_COMPLETED,
            "activation_name": candidate_data.get("activation_name", DEFAULT_ACTIVATION),
            "all_correlations": [],
            "numerator": DEFAULT_NUMERATOR,
            "denominator": DEFAULT_DENOMINATOR,
            "best_corr_idx": NO_BEST_CORR_IDX,
            "error_message": str(e),
        }
        return result_dict, {}


def _get_activation_function(name: str):
    """Resolve an activation name to the single callable ``CandidateUnit`` expects.

    Uses juniper-cascor-model's canonical ``ActivationWithDerivative.ACTIVATION_MAP`` (both
    TitleCase nn-module and lowercase functional variants) so the worker resolves exactly the
    activations cascor dispatches -- fixing the ``Unknown activation 'Tanh'`` fallback to a
    different activation (CW-05 gap #4). ``CandidateUnit`` wraps this callable in
    ``ActivationWithDerivative``, which supplies the derivative, so the worker no longer
    hand-maintains a partial ``(fn, derivative)`` map -- which also mismatched the current
    ``CandidateUnit`` API (it takes a callable, not a tuple).

    CW-08: ``candidate_unit`` (juniper-cascor-model) pulls torch, so this stays lazy.
    """
    from utils.activation import ActivationWithDerivative

    amap = ActivationWithDerivative.ACTIVATION_MAP
    fn = amap.get(name)
    if fn is None and isinstance(name, str):
        fn = amap.get(name.lower())
    if fn is None:
        logger.warning("Unknown activation '%s', falling back to '%s'", name, DEFAULT_ACTIVATION)
        fn = amap.get(DEFAULT_ACTIVATION) or amap.get(str(DEFAULT_ACTIVATION).lower())
    return fn
