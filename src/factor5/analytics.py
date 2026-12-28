"""Advanced diagnostics: ablation, single-factor baselines, regime breakdown,
cost sensitivity, block bootstrap CI, Monte Carlo trade reshuffle, cash yield check,
and untuned cross-instrument robustness.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

from .data import load_aligned_data
from .engine import BacktestEngine
from .factors import FACTOR_NAMES, compute_factors


def compute_period_returns(eq_df: pd.DataFrame, initial_capital: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Annual and monthly return tables comparing strategy vs Buy & Hold."""
    annual_rows = []
    prev_s, prev_b = initial_capital, initial_capital
    for yr, grp in eq_df.groupby(eq_df.index.year):
        end_s = float(grp["equity"].iloc[-1])
        end_b = float(grp["bh_equity"].iloc[-1])
        s_ret = (end_s / prev_s - 1.0) * 100.0
        b_ret = (end_b / prev_b - 1.0) * 100.0
        annual_rows.append(
            {
                "year": int(yr),
                "strategy_return_pct": round(s_ret, 2),
                "benchmark_return_pct": round(b_ret, 2),
                "excess_return_pct": round(s_ret - b_ret, 2),
                "max_drawdown_pct": round(float(grp["drawdown_pct"].min()), 2),
                "end_equity": round(end_s, 2),
            }
        )
        prev_s, prev_b = end_s, end_b

    monthly_rows = []
    prev_ms, prev_mb = initial_capital, initial_capital
    for (yr, mo), grp in eq_df.groupby([eq_df.index.year, eq_df.index.month]):
        end_s = float(grp["equity"].iloc[-1])
        end_b = float(grp["bh_equity"].iloc[-1])
        monthly_rows.append(
            {
                "year": int(yr),
                "month": int(mo),
                "period": f"{yr:04d}-{mo:02d}",
                "strategy_return_pct": round((end_s / prev_ms - 1.0) * 100.0, 2),
                "benchmark_return_pct": round((end_b / prev_mb - 1.0) * 100.0, 2),
                "end_equity": round(end_s, 2),
            }
        )
        prev_ms, prev_mb = end_s, end_b

    return pd.DataFrame(annual_rows), pd.DataFrame(monthly_rows)


def run_ablation_suite(
    cfg: Dict[str, Any],
    asset_df: pd.DataFrame,
    factors_df: pd.DataFrame,
) -> pd.DataFrame:
    """Compare Full 5-Factor vs Equal-Weight vs Leave-One-Out vs Single-Factor Standalone."""
    dev_s, dev_e = cfg["splits"]["dev_start"], cfg["splits"]["dev_end"]
    ho_s, ho_e = cfg["splits"]["holdout_start"], cfg["splits"]["holdout_end"]

    variants: List[tuple[str, str, List[str], Dict[str, float] | None]] = [
        ("ALL_5_LOCKED", "Full 5-Factor (Locked Weights)", list(FACTOR_NAMES), None),
        ("EQUAL_WEIGHT_5", "Full 5-Factor (Equal 20% Each)", list(FACTOR_NAMES), {k: 0.2 for k in FACTOR_NAMES}),
    ]
    for drop in FACTOR_NAMES:
        variants.append((f"DROP_{drop}", f"Leave-Out: {drop}", [f for f in FACTOR_NAMES if f != drop], None))
    for solo in FACTOR_NAMES:
        variants.append((f"ONLY_{solo}", f"Standalone: {solo}", [solo], {solo: 1.0}))

    rows = []
    for vid, label, active, w_ovr in variants:
        eng = BacktestEngine(cfg, active_factors=active, weight_override=w_ovr)
        d = eng.run(asset_df, factors_df, dev_s, dev_e)
        h = eng.run(asset_df, factors_df, ho_s, ho_e)
        rows.append(
            {
                "variant": vid,
                "label": label,
                "dev_return_pct": round(d["metrics"]["Total Return (%)"], 2),
                "dev_sharpe": round(d["metrics"]["Sharpe Ratio"], 3),
                "dev_max_dd_pct": round(d["metrics"]["Max Drawdown (%)"], 2),
                "dev_win_rate_pct": round(d["metrics"]["Win Rate (%)"], 1),
                "dev_trades": int(d["metrics"]["Total Trades"]),
                "holdout_return_pct": round(h["metrics"]["Total Return (%)"], 2),
                "holdout_sharpe": round(h["metrics"]["Sharpe Ratio"], 3),
                "holdout_max_dd_pct": round(h["metrics"]["Max Drawdown (%)"], 2),
                "holdout_win_rate_pct": round(h["metrics"]["Win Rate (%)"], 1),
                "holdout_trades": int(h["metrics"]["Total Trades"]),
            }
        )
    df = pd.DataFrame(rows)
    base_dev = float(df.loc[df["variant"] == "ALL_5_LOCKED", "dev_sharpe"].iloc[0])
    base_ho = float(df.loc[df["variant"] == "ALL_5_LOCKED", "holdout_sharpe"].iloc[0])
    df["dev_sharpe_delta"] = (df["dev_sharpe"] - base_dev).round(3)
    df["holdout_sharpe_delta"] = (df["holdout_sharpe"] - base_ho).round(3)
    return df


def run_cost_sensitivity(cfg: Dict[str, Any], asset_df: pd.DataFrame, factors_df: pd.DataFrame) -> pd.DataFrame:
    start_d, end_d = cfg["splits"]["dev_start"], cfg["splits"]["holdout_end"]
    eng = BacktestEngine(cfg)
    rows = []
    for mult in (0.0, 0.5, 1.0, 2.0, 4.0):
        res = eng.run(asset_df, factors_df, start_d, end_d, cost_multiplier=mult)
        m = res["metrics"]
        rows.append(
            {
                "cost_multiplier": f"{mult:g}x",
                "commission_pct_side": round(res["commission_pct"], 3),
                "slippage_bps_side": round(res["slippage_bps"], 1),
                "round_trip_bps": round((res["commission_pct"] * 100.0 + res["slippage_bps"]) * 2.0, 1),
                "total_return_pct": round(m["Total Return (%)"], 2),
                "sharpe": round(m["Sharpe Ratio"], 3),
                "max_dd_pct": round(m["Max Drawdown (%)"], 2),
                "commissions_usd": round(m["Total Commissions ($)"], 2),
                "trades": int(m["Total Trades"]),
            }
        )
    return pd.DataFrame(rows)


def compute_regime_breakdown(eq_df: pd.DataFrame, factors_df: pd.DataFrame) -> pd.DataFrame:
    """Classify days into market regimes (causal SMA200 & vol percentile) and compare returns."""
    joined = eq_df.join(factors_df[["_sma_slow", "_vol_pct_rank"]], how="left").copy()
    joined["strat_r"] = joined["equity"].pct_change().fillna(0.0)
    joined["bh_r"] = joined["bh_equity"].pct_change().fillna(0.0)

    def _classify(r: pd.Series) -> str:
        above = pd.notna(r["_sma_slow"]) and r["close"] >= r["_sma_slow"]
        high_vol = pd.notna(r["_vol_pct_rank"]) and r["_vol_pct_rank"] >= 70.0
        if above and not high_vol:
            return "Bull (Calm)"
        if above and high_vol:
            return "Bull (Volatile)"
        if not above and high_vol:
            return "Bear / Crisis (High Vol)"
        return "Bear / Grind (Low-Med Vol)"

    joined["regime"] = joined.apply(_classify, axis=1)
    rows = []
    order = ["Bull (Calm)", "Bull (Volatile)", "Bear / Grind (Low-Med Vol)", "Bear / Crisis (High Vol)"]
    for reg in order:
        grp = joined[joined["regime"] == reg]
        if len(grp) == 0:
            continue
        sr = grp["strat_r"].values
        br = grp["bh_r"].values
        s_ann = float(np.mean(sr) * 252.0 * 100.0)
        b_ann = float(np.mean(br) * 252.0 * 100.0)
        s_sh = float((np.mean(sr) / np.std(sr, ddof=1)) * np.sqrt(252.0)) if len(sr) > 2 and np.std(sr, ddof=1) > 0 else 0.0
        b_sh = float((np.mean(br) / np.std(br, ddof=1)) * np.sqrt(252.0)) if len(br) > 2 and np.std(br, ddof=1) > 0 else 0.0
        rows.append(
            {
                "regime": reg,
                "days": int(len(grp)),
                "share_pct": round(len(grp) / len(joined) * 100.0, 1),
                "strategy_ann_ret_pct": round(s_ann, 2),
                "benchmark_ann_ret_pct": round(b_ann, 2),
                "strategy_sharpe": round(s_sh, 3),
                "benchmark_sharpe": round(b_sh, 3),
                "avg_exposure_pct": round(float(grp["exposure_pct"].mean()), 1),
            }
        )
    return pd.DataFrame(rows)


def run_block_bootstrap(eq_df: pd.DataFrame, iterations: int = 2000, block_size: int = 20, seed: int = 42) -> Dict[str, Any]:
    """Stationary-style moving block bootstrap comparing Sharpe and Max DD vs Buy & Hold."""
    rng = np.random.default_rng(seed)
    sr = eq_df["equity"].pct_change().dropna().values
    br = eq_df["bh_equity"].pct_change().dropna().values
    n = len(sr)
    if n < block_size * 2:
        return {}

    n_blocks = int(np.ceil(n / block_size))
    s_sharpes = np.empty(iterations)
    b_sharpes = np.empty(iterations)
    s_mdds = np.empty(iterations)
    b_mdds = np.empty(iterations)

    for k in range(iterations):
        starts = rng.integers(0, n - block_size + 1, size=n_blocks)
        idx = np.concatenate([np.arange(st, st + block_size) for st in starts])[:n]
        rs, rb = sr[idx], br[idx]
        s_sharpes[k] = (np.mean(rs) / np.std(rs) * np.sqrt(252.0)) if np.std(rs) > 0 else 0.0
        b_sharpes[k] = (np.mean(rb) / np.std(rb) * np.sqrt(252.0)) if np.std(rb) > 0 else 0.0
        eq_s = np.cumprod(1.0 + rs)
        eq_b = np.cumprod(1.0 + rb)
        s_mdds[k] = np.min((eq_s - np.maximum.accumulate(eq_s)) / np.maximum.accumulate(eq_s)) * 100.0
        b_mdds[k] = np.min((eq_b - np.maximum.accumulate(eq_b)) / np.maximum.accumulate(eq_b)) * 100.0

    return {
        "iterations": iterations,
        "block_size_days": block_size,
        "strategy_sharpe_ci95": [round(float(np.percentile(s_sharpes, 2.5)), 3), round(float(np.percentile(s_sharpes, 97.5)), 3)],
        "benchmark_sharpe_ci95": [round(float(np.percentile(b_sharpes, 2.5)), 3), round(float(np.percentile(b_sharpes, 97.5)), 3)],
        "prob_lower_drawdown_than_bh_pct": round(float(np.mean(s_mdds > b_mdds) * 100.0), 1),
        "strategy_mdd_median_pct": round(float(np.median(s_mdds)), 2),
        "benchmark_mdd_median_pct": round(float(np.median(b_mdds)), 2),
    }


def run_monte_carlo_trades(trades_df: pd.DataFrame, initial_capital: float, iterations: int = 2000, seed: int = 42) -> Dict[str, Any]:
    """Reshuffle closed trade returns to test sequence-risk sensitivity."""
    if trades_df.empty or len(trades_df) < 3:
        return {}
    rng = np.random.default_rng(seed)
    # Approximate equity-level impact using actual position_pct * pnl_pct
    impacts = ((trades_df["position_pct"].values / 100.0) * (trades_df["pnl_pct"].values / 100.0))
    mdds = np.empty(iterations)
    finals = np.empty(iterations)
    for k in range(iterations):
        perm = rng.permutation(impacts)
        eq = initial_capital * np.cumprod(1.0 + perm)
        peak = np.maximum.accumulate(np.insert(eq, 0, initial_capital))[1:]
        mdds[k] = np.min((eq - peak) / peak) * 100.0
        finals[k] = eq[-1]
    return {
        "iterations": iterations,
        "terminal_equity_p5": round(float(np.percentile(finals, 5)), 2),
        "terminal_equity_p50": round(float(np.percentile(finals, 50)), 2),
        "terminal_equity_p95": round(float(np.percentile(finals, 95)), 2),
        "max_dd_p5_worst_pct": round(float(np.percentile(mdds, 5)), 2),
        "max_dd_p50_pct": round(float(np.percentile(mdds, 50)), 2),
        "max_dd_p95_best_pct": round(float(np.percentile(mdds, 95)), 2),
        "mdd_distribution": [round(float(x), 3) for x in mdds[:1000]],
    }


def compute_cash_yield_comparison(eq_df: pd.DataFrame, initial_capital: float, annual_yield_pct: float = 4.0) -> Dict[str, Any]:
    """Reference-only overlay showing return if idle cash earned T-bill interest (core remains 0%)."""
    daily_rate = (1.0 + annual_yield_pct / 100.0) ** (1.0 / 252.0) - 1.0
    cash_frac = (eq_df["cash"] / eq_df["equity"]).clip(0.0, 1.0).values
    base_r = eq_df["equity"].pct_change().fillna(0.0).values
    adj_r = base_r + cash_frac * daily_rate
    adj_eq = initial_capital * np.cumprod(1.0 + adj_r)
    tot_ret = (adj_eq[-1] / initial_capital - 1.0) * 100.0
    sharpe = (np.mean(adj_r[1:]) / np.std(adj_r[1:], ddof=1) * np.sqrt(252.0)) if np.std(adj_r[1:], ddof=1) > 0 else 0.0
    return {
        "annual_yield_pct": annual_yield_pct,
        "core_0pct_return_pct": round(float((eq_df["equity"].iloc[-1] / initial_capital - 1.0) * 100.0), 2),
        "with_tbill_sweep_return_pct": round(float(tot_ret), 2),
        "with_tbill_sweep_sharpe": round(float(sharpe), 3),
        "avg_idle_cash_pct": round(float(cash_frac.mean() * 100.0), 1),
    }


def run_cross_instrument_check(cfg: Dict[str, Any], root_dir: Path) -> pd.DataFrame:
    """Test the EXACT locked SPY weights without re-tuning on QQQ & IWM (generalization check)."""
    symbols = [cfg["product"]["symbol"]] + list(cfg["product"].get("robustness_symbols", []))
    dev_s, ho_e = cfg["splits"]["dev_start"], cfg["splits"]["holdout_end"]
    rows = []
    for sym in symbols:
        csv_path = root_dir / cfg["product"]["data_dir"] / f"{sym}_daily.csv"
        if not csv_path.exists():
            continue
        local_cfg = dict(cfg)
        local_cfg["product"] = dict(cfg["product"], symbol=sym)
        a_df, x_df = load_aligned_data(local_cfg, root_dir=root_dir, symbol_override=sym)
        f_df = compute_factors(a_df, x_df, cfg["factors"]["params"])
        res = BacktestEngine(local_cfg).run(a_df, f_df, dev_s, ho_e)
        m, b = res["metrics"], res["benchmark_metrics"]
        rows.append(
            {
                "symbol": sym,
                "role": "Primary" if sym == cfg["product"]["symbol"] else "Untuned Check",
                "return_pct": round(m["Total Return (%)"], 2),
                "bh_return_pct": round(b["Total Return (%)"], 2),
                "sharpe": round(m["Sharpe Ratio"], 3),
                "bh_sharpe": round(b["Sharpe Ratio"], 3),
                "max_dd_pct": round(m["Max Drawdown (%)"], 2),
                "bh_max_dd_pct": round(b["Max Drawdown (%)"], 2),
                "win_rate_pct": round(m["Win Rate (%)"], 1),
                "trades": int(m["Total Trades"]),
            }
        )
    return pd.DataFrame(rows)
