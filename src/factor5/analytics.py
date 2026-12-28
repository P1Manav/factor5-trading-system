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
    disable_breaker: bool = False,
) -> pd.DataFrame:
    """Compare Full 5-Factor vs Equal-Weight vs Leave-One-Out vs Standalone.

    When disable_breaker=True, disables the 12% permanent circuit breaker so factor value
    can be judged without halted-forever confounding.
    """
    import copy

    local_cfg = copy.deepcopy(cfg)
    if disable_breaker:
        local_cfg["targets_and_limits"]["max_overall_drawdown_pct"] = 999.0

    dev_s, dev_e = local_cfg["splits"]["dev_start"], local_cfg["splits"]["dev_end"]
    ho_s, ho_e = local_cfg["splits"]["holdout_start"], local_cfg["splits"]["holdout_end"]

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
        eng = BacktestEngine(local_cfg, active_factors=active, weight_override=w_ovr)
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
                "dev_halted": bool(d["metrics"]["Circuit Breaker Triggered"]),
                "holdout_return_pct": round(h["metrics"]["Total Return (%)"], 2),
                "holdout_sharpe": round(h["metrics"]["Sharpe Ratio"], 3),
                "holdout_max_dd_pct": round(h["metrics"]["Max Drawdown (%)"], 2),
                "holdout_win_rate_pct": round(h["metrics"]["Win Rate (%)"], 1),
                "holdout_trades": int(h["metrics"]["Total Trades"]),
                "holdout_halted": bool(h["metrics"]["Circuit Breaker Triggered"]),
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


def compute_relative_risk_metrics(eq_df: pd.DataFrame, trades_df: pd.DataFrame) -> Dict[str, Any]:
    """Compute Beta, Alpha, Information Ratio, Ulcer Index, Capture Ratios, and streaks."""
    sr = eq_df["equity"].pct_change().dropna().values
    br = eq_df["bh_equity"].pct_change().dropna().values
    var_b = float(np.var(br, ddof=1))
    beta = float(np.cov(sr, br, ddof=1)[0, 1] / var_b) if var_b > 0 else 0.0
    alpha_ann = float((np.mean(sr) - beta * np.mean(br)) * 252.0 * 100.0)
    active = sr - br
    te_std = float(np.std(active, ddof=1))
    info_ratio = float((np.mean(active) / te_std) * np.sqrt(252.0)) if te_std > 0 else 0.0
    ulcer_index = float(np.sqrt(np.mean(np.square(eq_df["drawdown_pct"].values))))

    # Longest drawdown duration (consecutive trading days below peak)
    dd_vals = eq_df["drawdown_pct"].values
    max_dd_dur = cur = 0
    for d in dd_vals:
        if d < -1e-9:
            cur += 1
            if cur > max_dd_dur:
                max_dd_dur = cur
        else:
            cur = 0

    # Monthly upside / downside capture ratios
    m_ret = eq_df[["equity", "bh_equity"]].resample("ME").last().pct_change().dropna()
    up_m = m_ret[m_ret["bh_equity"] > 0]
    dn_m = m_ret[m_ret["bh_equity"] < 0]
    upside_cap = float((up_m["equity"].mean() / up_m["bh_equity"].mean()) * 100.0) if len(up_m) else 0.0
    downside_cap = float((dn_m["equity"].mean() / dn_m["bh_equity"].mean()) * 100.0) if len(dn_m) else 0.0

    # Win/loss streaks
    max_win_streak = max_loss_streak = cw = cl = 0
    if not trades_df.empty:
        for pnl in trades_df["pnl_dollars"].values:
            if pnl > 0:
                cw += 1
                cl = 0
                max_win_streak = max(max_win_streak, cw)
            else:
                cl += 1
                cw = 0
                max_loss_streak = max(max_loss_streak, cl)

    return {
        "beta": round(beta, 3),
        "alpha_ann_pct": round(alpha_ann, 2),
        "information_ratio": round(info_ratio, 3),
        "ulcer_index": round(ulcer_index, 2),
        "max_dd_duration_days": int(max_dd_dur),
        "monthly_upside_capture_pct": round(upside_cap, 1),
        "monthly_downside_capture_pct": round(downside_cap, 1),
        "avg_exposure_pct": round(float(eq_df["exposure_pct"].mean()), 1),
        "max_exposure_pct": round(float(eq_df["exposure_pct"].max()), 1),
        "avg_nonzero_exposure_pct": round(float(eq_df.loc[eq_df["exposure_pct"] > 0, "exposure_pct"].mean()), 1) if (eq_df["exposure_pct"] > 0).any() else 0.0,
        "max_win_streak": int(max_win_streak),
        "max_loss_streak": int(max_loss_streak),
    }


def compute_exit_forensics(trades_df: pd.DataFrame) -> pd.DataFrame:
    """Summarize closed trades grouped by exit mechanism (STOP_LOSS, TRAILING_STOP, SIGNAL, etc.)."""
    if trades_df.empty:
        return pd.DataFrame()
    rows = []
    for etype, grp in trades_df.groupby("exit_type"):
        rows.append(
            {
                "exit_type": str(etype),
                "count": int(len(grp)),
                "share_pct": round(len(grp) / len(trades_df) * 100.0, 1),
                "avg_pnl_pct": round(float(grp["pnl_pct"].mean()), 2),
                "total_pnl_usd": round(float(grp["pnl_dollars"].sum()), 2),
                "avg_hold_days": round(float(grp["holding_days"].mean()), 1),
                "same_day_exits": int((grp["holding_days"] == 0).sum()),
            }
        )
    return pd.DataFrame(rows).sort_values("count", ascending=False).reset_index(drop=True)


def run_dev_parameter_grid(
    cfg: Dict[str, Any],
    asset_df: pd.DataFrame,
    factors_df: pd.DataFrame,
) -> pd.DataFrame:
    """Dev-ONLY plateau robustness grid (entry_threshold x stop_loss_pct). Never touches Holdout."""
    import copy

    dev_s, dev_e = cfg["splits"]["dev_start"], cfg["splits"]["dev_end"]
    entries = (0.10, 0.14, 0.18, 0.22, 0.26)
    stops = (1.5, 2.0, 2.5, 3.5, 4.5)
    rows = []
    for et in entries:
        for sl in stops:
            local = copy.deepcopy(cfg)
            local["strategy"]["entry_threshold"] = et
            local["strategy"]["stop_loss_pct"] = sl
            res = BacktestEngine(local).run(asset_df, factors_df, dev_s, dev_e)
            m = res["metrics"]
            rows.append(
                {
                    "entry_threshold": et,
                    "stop_loss_pct": sl,
                    "dev_sharpe": round(m["Sharpe Ratio"], 3),
                    "dev_return_pct": round(m["Total Return (%)"], 2),
                    "dev_max_dd_pct": round(m["Max Drawdown (%)"], 2),
                    "dev_trades": int(m["Total Trades"]),
                }
            )
    return pd.DataFrame(rows)


def compute_vix_validation(
    cfg: Dict[str, Any],
    factors_df: pd.DataFrame,
    decisions_df: pd.DataFrame,
    root_dir: Path,
) -> tuple[pd.DataFrame, Dict[str, Any]]:
    """Cross-check internal causal volatility_regime against real CBOE ^VIX implied volatility."""
    vix_path = root_dir / cfg["product"]["data_dir"] / "VIX_daily.csv"
    if not vix_path.exists():
        return pd.DataFrame(), {}
    vix = pd.read_csv(vix_path)
    vix["Date"] = pd.to_datetime(vix["Date"])
    vix = vix.sort_values("Date").drop_duplicates(subset=["Date"], keep="last").set_index("Date")

    dec = decisions_df.copy()
    dec["date"] = pd.to_datetime(dec["date"])
    dec = dec.set_index("date")
    joined = pd.DataFrame(
        {
            "vix_close": vix["Close"],
            "vol_regime": factors_df["volatility_regime"],
            "rv20_pct": factors_df["_rv_20_ann_pct"],
            "vetoed": dec["vetoed"],
        }
    ).loc[dec.index].dropna(subset=["vix_close", "vol_regime"])

    if len(joined) < 30:
        return pd.DataFrame(), {}

    # Expected strong NEGATIVE correlation: higher VIX -> lower (more fearful) volatility_regime score
    corr_vix_factor = float(joined["vix_close"].corr(joined["vol_regime"]))
    corr_vix_rv = float(joined["vix_close"].corr(joined["rv20_pct"]))
    veto_days = joined[joined["vetoed"] == 1]
    calm_days = joined[joined["vetoed"] == 0]
    summary = {
        "corr_vix_vs_vol_regime": round(corr_vix_factor, 3),
        "corr_vix_vs_rv20": round(corr_vix_rv, 3),
        "avg_vix_when_vetoed": round(float(veto_days["vix_close"].mean()), 2) if len(veto_days) else 0.0,
        "avg_vix_otherwise": round(float(calm_days["vix_close"].mean()), 2) if len(calm_days) else 0.0,
        "veto_days_count": int(len(veto_days)),
        "vix_gt_30_days": int((joined["vix_close"] >= 30.0).sum()),
    }
    return joined, summary


def run_risk_layer_ablation(
    cfg: Dict[str, Any],
    asset_df: pd.DataFrame,
    factors_df: pd.DataFrame,
    fixed_size_pct: float = 60.0,
) -> pd.DataFrame:
    """One-change-at-a-time risk-layer ablation holding position size FIXED (default 60%).

    Prevents stop width changes from altering position size and confounding results.
    """
    import copy

    s_d, e_d = cfg["splits"]["dev_start"], cfg["splits"]["holdout_end"]

    def _variant(
        stop: float | None = None,
        trail_act: float | None = None,
        vol_veto: float | None = None,
        pauses_off: bool = False,
        breaker_off: bool = False,
    ) -> Dict[str, Any]:
        c = copy.deepcopy(cfg)
        if stop is not None:
            c["strategy"]["stop_loss_pct"] = stop
        if trail_act is not None:
            c["strategy"]["trailing_activation_pct"] = trail_act
        if vol_veto is not None:
            c["strategy"]["vol_veto_threshold"] = vol_veto
        if pauses_off:
            c["targets_and_limits"]["daily_loss_limit_pct"] = 999.0
            c["targets_and_limits"]["monthly_loss_limit_pct"] = 999.0
        if breaker_off:
            c["targets_and_limits"]["max_overall_drawdown_pct"] = 999.0
        return c

    cases = [
        ("Fixed 60% · All controls on", cfg),
        ("Remove volatility veto only", _variant(vol_veto=-2.0)),
        ("Remove hard stop only", _variant(stop=99.0)),
        ("Remove trailing stop only", _variant(trail_act=999.0)),
        ("Remove daily/monthly pauses only", _variant(pauses_off=True)),
        ("Remove circuit breaker only", _variant(breaker_off=True)),
        ("All controls off (signals only, 60%)", _variant(stop=99.0, trail_act=999.0, vol_veto=-2.0, pauses_off=True, breaker_off=True)),
    ]
    rows = []
    for label, local_cfg in cases:
        res = BacktestEngine(local_cfg, fixed_position_pct=fixed_size_pct).run(asset_df, factors_df, s_d, e_d)
        m = res["metrics"]
        rows.append(
            {
                "configuration": label,
                "return_pct": round(m["Total Return (%)"], 2),
                "sharpe": round(m["Sharpe Ratio"], 3),
                "max_dd_pct": round(m["Max Drawdown (%)"], 2),
                "ann_vol_pct": round(m["Annualized Volatility (%)"], 2),
                "win_rate_pct": round(m["Win Rate (%)"], 1),
                "trades": int(m["Total Trades"]),
                "halted": bool(m["Circuit Breaker Triggered"]),
            }
        )
    return pd.DataFrame(rows)
