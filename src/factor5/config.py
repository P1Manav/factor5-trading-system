"""Configuration loader, validation, and runtime override helpers."""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

REQUIRED_SECTIONS = (
    "product",
    "splits",
    "factors",
    "strategy",
    "costs",
    "targets_and_limits",
)


def load_config(path: str | Path) -> Dict[str, Any]:
    """Load and validate the strategy YAML configuration."""
    cfg_path = Path(path)
    if not cfg_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {cfg_path}")
    with cfg_path.open("r", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    if not isinstance(cfg, dict):
        raise ValueError("Configuration root must be a YAML mapping")
    missing = [sec for sec in REQUIRED_SECTIONS if sec not in cfg]
    if missing:
        raise ValueError(f"Configuration missing required section(s): {missing}")

    weights = cfg["factors"].get("weights", {})
    if not weights or sum(float(v) for v in weights.values()) <= 0:
        raise ValueError("factors.weights must contain positive numeric values")
    if float(cfg["strategy"]["stop_loss_pct"]) <= 0:
        raise ValueError("strategy.stop_loss_pct must be positive")
    if float(cfg["strategy"]["initial_capital"]) <= 0:
        raise ValueError("strategy.initial_capital must be positive")
    return cfg


def apply_overrides(
    cfg: Dict[str, Any],
    symbol: Optional[str] = None,
    entry_threshold: Optional[float] = None,
    exit_threshold: Optional[float] = None,
    stop_loss_pct: Optional[float] = None,
    max_drawdown_pct: Optional[float] = None,
    cost_multiplier: Optional[float] = None,
    weights_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Return a deep copy of cfg with optional CLI overrides applied cleanly."""
    out = copy.deepcopy(cfg)
    if symbol:
        out["product"]["symbol"] = symbol.upper()
    if entry_threshold is not None:
        out["strategy"]["entry_threshold"] = float(entry_threshold)
    if exit_threshold is not None:
        out["strategy"]["exit_threshold"] = float(exit_threshold)
    if stop_loss_pct is not None:
        out["strategy"]["stop_loss_pct"] = float(stop_loss_pct)
    if max_drawdown_pct is not None:
        out["targets_and_limits"]["max_overall_drawdown_pct"] = float(max_drawdown_pct)
    if cost_multiplier is not None:
        out["costs"]["commission_pct"] = float(out["costs"]["commission_pct"]) * float(cost_multiplier)
        out["costs"]["slippage_bps"] = float(out["costs"]["slippage_bps"]) * float(cost_multiplier)
    if weights_override:
        parsed: Dict[str, float] = {}
        for pair in weights_override.split(","):
            key, val = pair.split("=", 1)
            parsed[key.strip()] = float(val.strip())
        for k, v in parsed.items():
            if k not in out["factors"]["weights"]:
                raise ValueError(f"Unknown factor name in --weights: {k}")
            if v < 0:
                raise ValueError(f"Factor weight must be non-negative: {k}={v}")
            out["factors"]["weights"][k] = v
    return out
