"""Invariant-preserving market stress testing scenarios."""
from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd

from .engine import BacktestEngine
from .factors import compute_factors


def _window_positions(df: pd.DataFrame, start_date: str, end_date: str) -> np.ndarray:
    mask = (df.index >= pd.Timestamp(start_date)) & (df.index <= pd.Timestamp(end_date))
    return df.index.get_indexer(df.index[mask])


def apply_equity_crash(df: pd.DataFrame, start_i: int, drop_pct: float = 0.25, shock_days: int = 15) -> pd.DataFrame:
    """Multiplicative multi-day drawdown preserving OHLC invariants."""
    out = df.copy()
    daily_mult = (1.0 - drop_pct) ** (1.0 / shock_days)
    for k in range(shock_days):
        if start_i + k < len(out):
            mult = daily_mult ** (k + 1)
            for col in ("Open", "High", "Low", "Close"):
                out.iloc[start_i + k, out.columns.get_loc(col)] *= mult
    tail_start = start_i + shock_days
    for col in ("Open", "High", "Low", "Close"):
        out.iloc[tail_start:, out.columns.get_loc(col)] *= (1.0 - drop_pct)
    return out


def apply_volatility_burst(
    df: pd.DataFrame,
    start_i: int,
    vol_factor: float = 2.2,
    duration: int = 40,
    seed: int = 42,
) -> pd.DataFrame:
    """Amplify daily return dispersion while keeping OHLCV invariants intact."""
    rng = np.random.default_rng(seed)
    out = df.copy()
    rets = out["Close"].pct_change().fillna(0.0).values.copy()
    base_std = float(np.std(rets[max(0, start_i - 60):start_i])) or 0.01
    prev_close = float(out["Close"].iloc[start_i - 1])
    for i in range(start_i, len(out)):
        if i < start_i + duration:
            shocked_ret = rets[i] * vol_factor + rng.normal(0.0, base_std * 0.5)
        else:
            shocked_ret = rets[i]
        shocked_ret = max(shocked_ret, -0.18)
        new_close = prev_close * (1.0 + shocked_ret)
        scale = new_close / float(out["Close"].iloc[i])
        for col in ("Open", "High", "Low", "Close"):
            out.iloc[i, out.columns.get_loc(col)] = float(out.iloc[i, out.columns.get_loc(col)]) * scale
        prev_close = new_close
    return out


def apply_overnight_gap_shock(df: pd.DataFrame, start_i: int, gap_pct: float = 0.10) -> pd.DataFrame:
    """Single-bar -10% overnight gap down to test conservative Open-fill stop-loss behavior."""
    out = df.copy()
    mult = 1.0 - gap_pct
    for col in ("Open", "High", "Low", "Close"):
        out.iloc[start_i:, out.columns.get_loc(col)] *= mult
    return out


def apply_credit_freeze(aux_df: pd.DataFrame, start_i: int, drop_pct: float = 0.15, shock_days: int = 15) -> pd.DataFrame:
    """Drop HYG relative to IEF to stress-test the bonus cross-asset credit factor."""
    out = aux_df.copy()
    daily_mult = (1.0 - drop_pct) ** (1.0 / shock_days)
    for k in range(shock_days):
        if start_i + k < len(out):
            out.iloc[start_i + k, out.columns.get_loc("HYG_Close")] *= daily_mult ** (k + 1)
    out.iloc[start_i + shock_days:, out.columns.get_loc("HYG_Close")] *= (1.0 - drop_pct)
    return out


def apply_stagflation_grind(df: pd.DataFrame, start_i: int, daily_drag: float = -0.0008, duration: int = 126) -> pd.DataFrame:
    """Slow 6-month grinding bleed testing trend + volatility + drawdown protection."""
    out = df.copy()
    mult = 1.0
    for i in range(start_i, len(out)):
        if i < start_i + duration:
            mult *= (1.0 + daily_drag)
        for col in ("Open", "High", "Low", "Close"):
            out.iloc[i, out.columns.get_loc(col)] *= mult
    return out


def run_stress_suite(
    cfg: Dict[str, Any],
    asset_df: pd.DataFrame,
    aux_df: pd.DataFrame,
    factors_df: pd.DataFrame,
) -> pd.DataFrame:
    """Run baseline + 5 market stress scenarios on the Dev window."""
    dev_s, dev_e = cfg["splits"]["dev_start"], cfg["splits"]["dev_end"]
    eng = BacktestEngine(cfg)
    params = cfg["factors"]["params"]
    pos = _window_positions(asset_df, dev_s, dev_e)
    shock_i = int(pos[len(pos) // 3])

    def _eval(name: str, desc: str, a_df: pd.DataFrame, x_df: pd.DataFrame, f_df: pd.DataFrame | None = None) -> Dict[str, Any]:
        fac = f_df if f_df is not None else compute_factors(a_df, x_df, params)
        res = eng.run(a_df, fac, dev_s, dev_e)
        m = res["metrics"]
        return {
            "scenario": name,
            "description": desc,
            "total_return_pct": round(m["Total Return (%)"], 2),
            "sharpe": round(m["Sharpe Ratio"], 3),
            "max_dd_pct": round(m["Max Drawdown (%)"], 2),
            "win_rate_pct": round(m["Win Rate (%)"], 1),
            "circuit_breaker": bool(m["Circuit Breaker Triggered"]),
            "trades": int(m["Total Trades"]),
        }

    rows: List[Dict[str, Any]] = [
        _eval("Baseline (Dev 2020-2024)", "Unshocked historical SPY + HYG/IEF data", asset_df, aux_df, factors_df),
        _eval("Volatility Shock (2.2x, 40d)", "Sudden 2.2x dispersion spike for 40 sessions", apply_volatility_burst(asset_df, shock_i), aux_df),
        _eval("Equity Crash (-25%, 15d)", "Acute multiplicative crash over 3 trading weeks", apply_equity_crash(asset_df, shock_i, 0.25, 15), aux_df),
        _eval("Overnight Gap-Down (-10%)", "Tests conservative Open-gap stop-loss fill", apply_overnight_gap_shock(asset_df, shock_i, 0.10), aux_df),
        _eval("Credit Freeze (HYG -15%, 15d)", "Bond market distress testing bonus credit factor", asset_df, apply_credit_freeze(aux_df, shock_i, 0.15, 15)),
        _eval("Stagflation Grind (6 months)", "-0.08%/day slow bleed across 126 sessions", apply_stagflation_grind(asset_df, shock_i, -0.0008, 126), aux_df),
    ]
    return pd.DataFrame(rows)
