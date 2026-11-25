"""Configurable contract review rules."""

from app.rules.defaults import DEFAULT_RULES
from app.rules.engine import evaluate_rules

__all__ = ["DEFAULT_RULES", "evaluate_rules"]
