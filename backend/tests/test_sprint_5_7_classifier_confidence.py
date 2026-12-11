"""A bad confidence number from the small model must not lose the reply (lab PC, Dec 11: confidence Infinity)."""
import math

from app.agents.replies.classifier import Classification


def _c(v):
    return Classification(label="Interested", confidence=v, rationale="x").confidence


def test_confidence_is_clamped():
    assert _c(float("inf")) == 0.5
    assert _c(float("nan")) == 0.5
    assert _c("high") == 0.5
    assert math.isclose(_c(85), 0.85)
    assert _c(-3) == 0.0
    assert _c(0.9) == 0.9
