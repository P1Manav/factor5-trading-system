"""Factor5 — Causal 5-Factor Trading Decision System."""

from .config import load_config
from .data import load_aligned_data, validate_ohlcv
from .decision_engine import Decision, DecisionEngine, format_waterfall
from .engine import BacktestEngine
from .factors import FACTOR_METADATA, FACTOR_NAMES, compute_factors
from .portfolio import Portfolio

__all__ = [
    "FACTOR_NAMES",
    "FACTOR_METADATA",
    "Portfolio",
    "Decision",
    "DecisionEngine",
    "BacktestEngine",
    "compute_factors",
    "format_waterfall",
    "load_config",
    "load_aligned_data",
    "validate_ohlcv",
]
