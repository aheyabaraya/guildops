"""Deterministic Excel/Sheets formula engine. Standard library only."""

from product.service.formula.evaluate import evaluate_formula, evaluate_to_shape
from product.service.formula.functions import DISPLAY_ONLY, SUPPORTED
from product.service.formula.values import Array, ExcelError, Unsupported, expect_equal, public_shape

ENGINE_FUNCTIONS = sorted(SUPPORTED)

__all__ = [
    "ENGINE_FUNCTIONS",
    "SUPPORTED",
    "DISPLAY_ONLY",
    "Array",
    "ExcelError",
    "Unsupported",
    "evaluate_formula",
    "evaluate_to_shape",
    "expect_equal",
    "public_shape",
]
