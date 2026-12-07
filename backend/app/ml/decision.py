"""Shared, manifest-driven uncertainty and high-risk decision rules."""

import math
from collections.abc import Mapping
from dataclasses import dataclass


class InvalidProbabilitiesError(ValueError):
    """Raised when a model output cannot safely be interpreted as probabilities."""


@dataclass(frozen=True, slots=True)
class DecisionFlags:
    """Uncertainty and high-risk flags computed for one probability stage."""

    needs_specialist: bool
    high_risk_alert: bool


def apply_decision_rules(
    probabilities: Mapping[str, float],
    *,
    uncertainty_threshold: float,
    high_risk_classes: frozenset[str],
    alert_probability_threshold: float,
    alert_top_k: int = 2,
) -> DecisionFlags:
    """Validate one categorical distribution and apply module-configured rules."""

    if not probabilities or not 0 < uncertainty_threshold <= 1:
        raise InvalidProbabilitiesError("Invalid model probability configuration.")
    if not 0 <= alert_probability_threshold <= 1 or alert_top_k < 1:
        raise InvalidProbabilitiesError("Invalid high-risk alert configuration.")
    values = tuple(probabilities.values())
    if any(not math.isfinite(value) or value < 0 or value > 1 for value in values):
        raise InvalidProbabilitiesError("Model returned invalid class probabilities.")
    if not math.isclose(sum(values), 1.0, rel_tol=1e-5, abs_tol=1e-5):
        raise InvalidProbabilitiesError("Model probabilities do not sum to one.")

    ranked = sorted(probabilities.items(), key=lambda item: item[1], reverse=True)
    return DecisionFlags(
        needs_specialist=ranked[0][1] < uncertainty_threshold,
        high_risk_alert=any(
            label in high_risk_classes and probability >= alert_probability_threshold
            for label, probability in ranked[:alert_top_k]
        ),
    )
