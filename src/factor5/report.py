"""Persist CSVs, JSON summary, dual-theme charts, interactive dashboard, and Markdown report."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import numpy as np
import pandas as pd

from .charts import generate_all_charts
from .dashboard import build_dashboard_html
from .factors import FACTOR_METADATA, FACTOR_NAMES


def _df_to_md(df: pd.DataFrame) -> str:
    if df.empty:
        return "_No rows._"
    headers = list(df.columns)
    lines = ["| " + " | ".join(str(h) for h in headers) + " |"]
    lines.append("| " + " | ".join("---" for _ in headers) + " |")
    for _, row in df.iterrows():
        cells = []
        for h in headers:
            v = row[h]
            if isinstance(v, (bool, np.bool_)):
                cells.append("Yes" if v else "No")
            elif isinstance(v, (int, np.integer)):
                cells.append(str(int(v)))
            elif isinstance(v, float):
                hl = str(h).lower()
                if np.isnan(v):
                    cells.append("-")
                elif float(v).is_integer() and hl in (
                    "year", "month", "trades", "dev_trades", "holdout_trades",
                    "days", "samples", "count", "same_day_exits",
                ):
                    cells.append(str(int(v)))
                elif "sharpe" in hl or "delta" in hl or "ic" in hl or "sortino" in hl:
                    cells.append(f"{v:.3f}")
                else:
                    cells.append(f"{v:.2f}")
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _targets_table(dev_res: Dict[str, Any], ho_res: Dict[str, Any], full_res: Dict[str, Any]) -> pd.DataFrame:
    rows = []
    for seg, res in [("Dev", dev_res), ("Holdout", ho_res), ("Full", full_res)]:
        t = res["targets"]
        for p in ("daily", "weekly", "monthly"):
            d = t[p]
            rows.append(
                {
                    "Segment": seg,
                    "Period": p.title(),
                    "Target (%)": d["target_pct"],
                    "Avg Actual (%)": d["avg_return_pct"],
                    "Hits": f"{d['hit_count']}/{d['periods']}",
                    "Hit Rate (%)": d["hit_rate_pct"],
                }
            )
    return pd.DataFrame(rows)


def _monthly_pivot_df(monthly_df: pd.DataFrame) -> pd.DataFrame:
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    piv = monthly_df.pivot(index="year", columns="month", values="strategy_return_pct").reindex(columns=range(1, 13))
    piv.columns = names
    piv.index.name = "Year"
    out = piv.reset_index()
    return out


def write_all_outputs(
    out_dir: Path,
    cfg: Dict[str, Any],
    dev_res: Dict[str, Any],
    holdout_res: Dict[str, Any],
    full_res: Dict[str, Any],
    annual_df: pd.DataFrame,
    monthly_df: pd.DataFrame,
    ablation_df: pd.DataFrame,
    cost_df: pd.DataFrame,
    stress_df: pd.DataFrame,
    regime_df: pd.DataFrame,
    corr_df: pd.DataFrame,
    ic_df: pd.DataFrame,
    cross_df: pd.DataFrame,
    block_bootstrap: Dict[str, Any],
    monte_carlo: Dict[str, Any],
    cash_yield_cmp: Dict[str, Any],
    relative_risk: Dict[str, Any] | None = None,
    exit_df: pd.DataFrame | None = None,
    dev_grid_df: pd.DataFrame | None = None,
    vix_df: pd.DataFrame | None = None,
    vix_summary: Dict[str, Any] | None = None,
    latest_signal: Dict[str, Any] | None = None,
    reconciliation: Dict[str, Any] | None = None,
    risk_layer_df: pd.DataFrame | None = None,
    ablation_nb_df: pd.DataFrame | None = None,
    block_bootstrap_dev: Dict[str, Any] | None = None,
    block_bootstrap_holdout: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    sym = cfg["product"]["symbol"]
    exit_df = exit_df if exit_df is not None else pd.DataFrame()
    dev_grid_df = dev_grid_df if dev_grid_df is not None else pd.DataFrame()
    vix_df = vix_df if vix_df is not None else pd.DataFrame()
    risk_layer_df = risk_layer_df if risk_layer_df is not None else pd.DataFrame()
    ablation_nb_df = ablation_nb_df if ablation_nb_df is not None else pd.DataFrame()
    relative_risk = relative_risk or {}
    vix_summary = vix_summary or {}
    latest_signal = latest_signal or {}
    reconciliation = reconciliation or {}
    block_bootstrap_dev = block_bootstrap_dev or {}
    block_bootstrap_holdout = block_bootstrap_holdout or {}

    # Save tabular artifacts
    full_res["equity_curve"].to_csv(out_dir / "equity_curve.csv")
    full_res["trades"].to_csv(out_dir / "trades.csv", index=False)
    full_res["decisions"].to_csv(out_dir / "decisions.csv", index=False)
    annual_df.to_csv(out_dir / "annual_returns.csv", index=False)
    monthly_df.to_csv(out_dir / "monthly_returns.csv", index=False)
    ablation_df.to_csv(out_dir / "ablation.csv", index=False)
    if not ablation_nb_df.empty:
        ablation_nb_df.to_csv(out_dir / "ablation_breaker_off.csv", index=False)
    cost_df.to_csv(out_dir / "cost_sensitivity.csv", index=False)
    stress_df.to_csv(out_dir / "stress_tests.csv", index=False)
    regime_df.to_csv(out_dir / "regime_breakdown.csv", index=False)
    corr_df.to_csv(out_dir / "factor_correlation.csv")
    ic_df.to_csv(out_dir / "factor_ic.csv", index=False)
    cross_df.to_csv(out_dir / "cross_instrument.csv", index=False)
    if not exit_df.empty:
        exit_df.to_csv(out_dir / "exit_forensics.csv", index=False)
    if not dev_grid_df.empty:
        dev_grid_df.to_csv(out_dir / "dev_parameter_grid.csv", index=False)
    if not vix_df.empty:
        vix_df.to_csv(out_dir / "vix_validation.csv")
    if not risk_layer_df.empty:
        risk_layer_df.to_csv(out_dir / "risk_layer_ablation.csv", index=False)

    chart_suites = generate_all_charts(
        out_dir=out_dir,
        cfg=cfg,
        full_res=full_res,
        ablation_df=ablation_nb_df if not ablation_nb_df.empty else ablation_df,
        monthly_df=monthly_df,
        corr_df=corr_df,
        regime_df=regime_df,
        mc_summary=monte_carlo,
        vix_df=vix_df,
        dev_grid_df=dev_grid_df,
        exit_df=exit_df,
    )

    summary = {
        "product": cfg["product"],
        "splits": cfg["splits"],
        "costs": cfg["costs"],
        "dev_metrics": dev_res["metrics"],
        "dev_benchmark": dev_res["benchmark_metrics"],
        "dev_exposure_matched": dev_res["exposure_matched_metrics"],
        "holdout_metrics": holdout_res["metrics"],
        "holdout_benchmark": holdout_res["benchmark_metrics"],
        "holdout_exposure_matched": holdout_res["exposure_matched_metrics"],
        "full_metrics": full_res["metrics"],
        "full_benchmark": full_res["benchmark_metrics"],
        "full_exposure_matched": full_res["exposure_matched_metrics"],
        "targets_dev": dev_res["targets"],
        "targets_holdout": holdout_res["targets"],
        "targets_full": full_res["targets"],
        "block_bootstrap": block_bootstrap,
        "block_bootstrap_dev": block_bootstrap_dev,
        "block_bootstrap_holdout": block_bootstrap_holdout,
        "monte_carlo": {k: v for k, v in monte_carlo.items() if k != "mdd_distribution"},
        "cash_yield_comparison": cash_yield_cmp,
        "relative_risk": relative_risk,
        "vix_summary": vix_summary,
        "latest_signal": latest_signal,
        "reconciliation": reconciliation,
        "open_position_full": full_res["open_position"],
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")

    build_dashboard_html(
        out_path=out_dir / "dashboard.html",
        cfg=cfg,
        summary=summary,
        chart_suites=chart_suites,
        trades_df=full_res["trades"],
        ablation_df=ablation_nb_df if not ablation_nb_df.empty else ablation_df,
        annual_df=annual_df,
        cost_df=cost_df,
        stress_df=stress_df,
        regime_df=regime_df,
        ic_df=ic_df,
        cross_df=cross_df,
        exit_df=exit_df,
        dev_grid_df=dev_grid_df,
        risk_layer_df=risk_layer_df,
        ablation_locked_df=ablation_df,
    )

    comp_rows = []
    for label, res in [
        (f"Dev ({cfg['splits']['dev_start']} -> {cfg['splits']['dev_end']})", dev_res),
        (f"Holdout ({cfg['splits']['holdout_start']} -> {cfg['splits']['holdout_end']}, seen)", holdout_res),
        (f"Full ({cfg['splits']['dev_start']} -> {cfg['splits']['holdout_end']})", full_res),
    ]:
        m, em, bh = res["metrics"], res["exposure_matched_metrics"], res["benchmark_metrics"]
        comp_rows.append(
            {
                "Segment": label,
                "Factor5 (%)": m["Total Return (%)"],
                "Exp-Matched (%)": em["Total Return (%)"],
                "B&H (%)": bh["Total Return (%)"],
                "Sharpe": m["Sharpe Ratio"],
                "EM Sharpe": em["Sharpe Ratio"],
                "B&H Sharpe": bh["Sharpe Ratio"],
                "Sortino": m["Sortino Ratio"],
                "Max DD (%)": m["Max Drawdown (%)"],
                "EM DD (%)": em["Max Drawdown (%)"],
                "B&H DD (%)": bh["Max Drawdown (%)"],
                "Win (%)": m["Win Rate (%)"],
                "Trades": int(m["Total Trades"]),
                "Avg Exp (%)": m["Avg Exposure (%)"],
            }
        )
    comp_df = pd.DataFrame(comp_rows)

    factor_rows = [
        {"Factor": k, "Weight": cfg["factors"]["weights"][k], "Cross-Asset": FACTOR_METADATA[k]["is_bonus"], "Formula": FACTOR_METADATA[k]["formula"]}
        for k in FACTOR_NAMES
    ]

    fm = full_res["metrics"]
    ho_ci = block_bootstrap_holdout.get("strategy_sharpe_ci95", [0, 0])
    dev_ci = block_bootstrap_dev.get("strategy_sharpe_ci95", [0, 0])
    full_ci = block_bootstrap.get("strategy_sharpe_ci95", [0, 0])
    ho_covers_zero = "yes" if (ho_ci[0] <= 0 <= ho_ci[1]) else "no"
    full_covers_zero = "yes" if (full_ci[0] <= 0 <= full_ci[1]) else "no"

    # Dev sensitivity grid summary (computed directly, no hand-typed adjectives)
    grid_neg = int((dev_grid_df["dev_sharpe"] < 0).sum()) if not dev_grid_df.empty else 0
    grid_tot = int(len(dev_grid_df)) if not dev_grid_df.empty else 0
    grid_min = float(dev_grid_df["dev_sharpe"].min()) if not dev_grid_df.empty else 0.0
    grid_max = float(dev_grid_df["dev_sharpe"].max()) if not dev_grid_df.empty else 0.0

    rt_bps = (float(cfg["costs"]["commission_pct"]) * 100.0 + float(cfg["costs"]["slippage_bps"])) * 2.0
    lim = cfg["targets_and_limits"]
    ev_c = full_res["targets"]["limit_event_counts"]

    md_parts = [
        f"# Backtest Report — Factor5 Trading Decision System ({sym})",
        "",
        f"- **Product / Market:** `{sym}` — {cfg['product']['market']} (total-return OHLC scaled by `Adj Close / Close`)",
        f"- **Cross-Asset Signal:** `{cfg['product']['credit_risk_symbol']}` / `{cfg['product']['treasury_symbol']}` total-return ratio momentum z-score (note: mixes credit spread risk with interest-rate/duration risk)",
        f"- **Splits:** Warmup `2019` | Dev `{cfg['splits']['dev_start']} → {cfg['splits']['dev_end']}` | Holdout `{cfg['splits']['holdout_start']} → {cfg['splits']['holdout_end']}` (already seen during prior checks; not retuned after viewing)",
        f"- **Costs:** `{cfg['costs']['commission_pct']:.2f}%` commission + `{cfg['costs']['slippage_bps']:.1f}` bps slippage per side (`{rt_bps:.0f}` bps round-trip)",
        "- **Execution:** Signal at bar `t` close fills at bar `t+1` open (zero lookahead)",
        f"- **Accounting Check:** Initial `${reconciliation.get('initial_capital',0):,.2f}` + closed P&L `${reconciliation.get('sum_closed_pnl',0):,.2f}` + open `${reconciliation.get('open_unrealized_pnl',0):,.2f}` vs final `${reconciliation.get('final_equity',0):,.2f}` (rounding diff `${reconciliation.get('rounding_diff',0):+.4f}`, PASS=`{reconciliation.get('passed')}`)",
        "- **Interactive View:** [`dashboard.html`](dashboard.html)",
        "",
        "## 1. Performance Summary (Strategy vs Exposure-Matched vs Buy & Hold)",
        "",
        "The **exposure-matched (`EM`)** benchmark holds a constant `SPY` weight equal to the strategy's average exposure in that segment, with the remainder in 0% cash (daily rebalanced). Low beta and lower drawdown relative to 100% buy-and-hold mostly reflect lower average market exposure.",
        "",
        _df_to_md(comp_df),
        "",
        f"- **Market beta vs `{sym}` (full):** `{relative_risk.get('beta')}` | **Ann. vol:** `{fm['Annualized Volatility (%)']:.2f}%` vs `{full_res['benchmark_metrics']['Annualized Volatility (%)']:.2f}%` B&H",
        f"- **Monthly upside / downside capture vs B&H:** `{relative_risk.get('monthly_upside_capture_pct')}%` / `{relative_risk.get('monthly_downside_capture_pct')}%`",
        f"- **Ulcer index:** `{relative_risk.get('ulcer_index')}` | **Max DD duration:** `{relative_risk.get('max_dd_duration_days')}` trading days",
        f"- **Sharpe 95% block-bootstrap CI (2,000×, 20d blocks):** Dev `{dev_ci}` | Holdout `{ho_ci}` (covers zero: **{ho_covers_zero}**, only `{int(holdout_res['metrics']['Total Trades'])}` trades) | Full `{full_ci}` (covers zero: **{full_covers_zero}**)",
        "",
        "![Equity and Drawdown](charts/equity_and_drawdown.png)",
        "",
        "## 2. Five Factors & Locked Weights",
        "",
        _df_to_md(pd.DataFrame(factor_rows)),
        "",
        "## 3. Profit Targets, Triggers & Actual Losses",
        "",
        f"- **Stop-loss trigger:** `-{cfg['strategy']['stop_loss_pct']:.1f}%` (trigger only; gaps and costs push realized losses past it). Actual worst trade: **`{fm['Worst Trade (%)']:.2f}%`** (`{fm['Trades Worse Than Stop Trigger']}` trades exceeded `-2.5%`).",
        f"- **Target risk per trade:** `{cfg['strategy']['risk_per_trade_pct']:.1f}%` of equity (target only; conviction scaling, gaps and costs exceed it). Actual worst loss as % of pre-entry equity: **`{fm['Worst Equity Loss (%)']:.2f}%`** (`{fm['Trades Worse Than Target Risk']}` trades exceeded `-1.5%`).",
        f"- **Daily pause (`-{lim['daily_loss_limit_pct']:.1f}%`, blocks next session open):** `{ev_c.get('DAILY_LOSS_LIMIT', 0)}` events | **Monthly pause (`-{lim['monthly_loss_limit_pct']:.1f}%`):** `{ev_c.get('MONTHLY_LOSS_LIMIT', 0)}` events | **Overall DD circuit breaker (`-{lim['max_overall_drawdown_pct']:.1f}%`):** `{fm['Circuit Breaker Triggered']}` | **Vol vetoes:** `{fm['Vetoed Signals']}`",
        "",
        _df_to_md(_targets_table(dev_res, holdout_res, full_res)),
        "",
        "### Exit-Type Forensics (Full Span)",
        "",
        _df_to_md(exit_df),
        "",
        "## 4. Profit by Year & Month",
        "",
        _df_to_md(annual_df),
        "",
        _df_to_md(_monthly_pivot_df(monthly_df)),
        "",
        "![Monthly Returns Heatmap](charts/monthly_returns_heatmap.png)",
        "",
        "### Performance by Market Regime (Full Span)",
        "",
        _df_to_md(regime_df),
        "",
        "## 5. Ablation Studies (Breaker-Off vs Locked Rules)",
        "",
        "Use the **breaker-off table** to compare factor value without permanent-halt confounding (`max_overall_drawdown_pct` disabled). The locked-rules table below it marks runs that halted permanently.",
        "",
        "### 5a. Factor Ablation — Breaker Off",
        "",
        _df_to_md(ablation_nb_df),
        "",
        "### 5b. Factor Ablation — Locked Rules (Halts Marked)",
        "",
        _df_to_md(ablation_df),
        "",
        "![Factor Ablation](charts/factor_ablation.png)",
        "",
        "![Factor Correlation](charts/factor_correlation.png)",
        "",
        "### Multi-Horizon Forward Rank IC (Dev Diagnostic Only)",
        "",
        _df_to_md(ic_df),
        "",
        "## 6. External CBOE `^VIX` Cross-Check",
        "",
        f"- **Correlation (`^VIX` vs `volatility_regime`):** `{vix_summary.get('corr_vix_vs_vol_regime')}` | **`^VIX` vs 20D realized vol:** `{vix_summary.get('corr_vix_vs_rv20')}`",
        f"- **Avg `^VIX` when vetoed vs otherwise:** `{vix_summary.get('avg_vix_when_vetoed')}` vs `{vix_summary.get('avg_vix_otherwise')}` (`{vix_summary.get('vix_gt_30_days')}` days with `VIX >= 30`)",
        "",
        "![VIX and Vol Regime](charts/vix_and_vol_regime.png)",
        "",
        "## 7. Dev Parameter Sensitivity & Monte Carlo Resampling",
        "",
        f"- **Dev-only grid (`entry_threshold × stop_loss_pct`):** `{grid_tot}` cells spanning Sharpe **`{grid_min:.3f}` to `{grid_max:.3f}`**, with **`{grid_neg}` negative cells**. Performance is sensitive to both entry threshold and stop width rather than uniform across the grid.",
        f"- **Monte Carlo trade-order reshuffle (2,000×):** Reshuffled Max DD median `{monte_carlo.get('max_dd_p50_pct', 0):.2f}%`, 5th pct (worst sequence) `{monte_carlo.get('max_dd_p5_worst_pct', 0):.2f}%`, 95th pct `{monte_carlo.get('max_dd_p95_best_pct', 0):.2f}%` (terminal equity is invariant to trade order under multiplicative compounding).",
        "",
        "![Dev Sensitivity and Exits](charts/dev_sensitivity_and_exits.png)",
        "",
        "![Rolling Sharpe](charts/rolling_sharpe.png)",
        "",
        "![Regime and Monte Carlo](charts/regime_and_montecarlo.png)",
        "",
        "## 8. One-Change-at-a-Time Risk-Layer Ablation (Fixed 60% Position Size)",
        "",
        "Position size is held fixed at `60%` across every row so changing stop width does not confound exposure.",
        "",
        _df_to_md(risk_layer_df),
        "",
        "## 9. Stress Tests (Dev Window)",
        "",
        _df_to_md(stress_df),
        "",
        "## 10. Transaction Cost Sensitivity (Full Span)",
        "",
        _df_to_md(cost_df),
        "",
        "## 11. Untuned Cross-Instrument Check (Same Locked SPY Weights)",
        "",
        _df_to_md(cross_df),
        "",
        "## 12. Optional Idle-Cash Reference (Not Used in Core 0% Baseline)",
        "",
        f"- Avg idle cash: `{cash_yield_cmp.get('avg_idle_cash_pct', 0):.1f}%` | Core 0% return: `{cash_yield_cmp.get('core_0pct_return_pct', 0):+.2f}%` | Hypothetical flat `{cash_yield_cmp.get('annual_yield_pct', 4.0):.1f}%` sweep: `{cash_yield_cmp.get('with_tbill_sweep_return_pct', 0):+.2f}%` (Sharpe `{cash_yield_cmp.get('with_tbill_sweep_sharpe', 0):.3f}`; actual T-bill rates varied widely from ~0% in 2020–2021 to ~5% in 2023–2024, so this flat rate is illustrative only).",
        "",
        "![Composite Score and Trades](charts/composite_score_and_trades.png)",
    ]
    (out_dir / "BACKTEST_REPORT.md").write_text("\n".join(md_parts), encoding="utf-8")
    return summary
