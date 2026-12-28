"""Persist CSVs, JSON summary, 8 charts, interactive HTML dashboard, and Markdown report."""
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
            if isinstance(v, (int, np.integer)):
                cells.append(str(int(v)))
            elif isinstance(v, float):
                hl = str(h).lower()
                if float(v).is_integer() and hl in (
                    "year", "month", "trades", "dev_trades", "holdout_trades",
                    "days", "samples", "count", "same_day_exits",
                ):
                    cells.append(str(int(v)))
                elif "sharpe" in hl or "delta" in hl or "ic" in hl:
                    cells.append(f"{v:.3f}")
                else:
                    cells.append(f"{v:.2f}")
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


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
) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    sym = cfg["product"]["symbol"]
    exit_df = exit_df if exit_df is not None else pd.DataFrame()
    dev_grid_df = dev_grid_df if dev_grid_df is not None else pd.DataFrame()
    vix_df = vix_df if vix_df is not None else pd.DataFrame()
    risk_layer_df = risk_layer_df if risk_layer_df is not None else pd.DataFrame()
    relative_risk = relative_risk or {}
    vix_summary = vix_summary or {}
    latest_signal = latest_signal or {}
    reconciliation = reconciliation or {}

    # Save tabular artifacts
    full_res["equity_curve"].to_csv(out_dir / "equity_curve.csv")
    full_res["trades"].to_csv(out_dir / "trades.csv", index=False)
    full_res["decisions"].to_csv(out_dir / "decisions.csv", index=False)
    annual_df.to_csv(out_dir / "annual_returns.csv", index=False)
    monthly_df.to_csv(out_dir / "monthly_returns.csv", index=False)
    ablation_df.to_csv(out_dir / "ablation.csv", index=False)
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
        ablation_df=ablation_df,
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
        "dev_metrics": dev_res["metrics"],
        "dev_benchmark": dev_res["benchmark_metrics"],
        "holdout_metrics": holdout_res["metrics"],
        "holdout_benchmark": holdout_res["benchmark_metrics"],
        "full_metrics": full_res["metrics"],
        "full_benchmark": full_res["benchmark_metrics"],
        "targets_full": full_res["targets"],
        "targets_holdout": holdout_res["targets"],
        "block_bootstrap": block_bootstrap,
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
        ablation_df=ablation_df,
        annual_df=annual_df,
        cost_df=cost_df,
        stress_df=stress_df,
        regime_df=regime_df,
        ic_df=ic_df,
        cross_df=cross_df,
        exit_df=exit_df,
        dev_grid_df=dev_grid_df,
        risk_layer_df=risk_layer_df,
    )

    comp_df = pd.DataFrame(
        [
            {
                "Segment": f"Dev ({cfg['splits']['dev_start']} -> {cfg['splits']['dev_end']})",
                "Return (%)": dev_res["metrics"]["Total Return (%)"],
                "B&H (%)": dev_res["benchmark_metrics"]["Total Return (%)"],
                "Sharpe": dev_res["metrics"]["Sharpe Ratio"],
                "B&H Sharpe": dev_res["benchmark_metrics"]["Sharpe Ratio"],
                "Max DD (%)": dev_res["metrics"]["Max Drawdown (%)"],
                "B&H DD (%)": dev_res["benchmark_metrics"]["Max Drawdown (%)"],
                "Win (%)": dev_res["metrics"]["Win Rate (%)"],
                "Trades": int(dev_res["metrics"]["Total Trades"]),
            },
            {
                "Segment": f"UNSEEN Holdout ({cfg['splits']['holdout_start']} -> {cfg['splits']['holdout_end']})",
                "Return (%)": holdout_res["metrics"]["Total Return (%)"],
                "B&H (%)": holdout_res["benchmark_metrics"]["Total Return (%)"],
                "Sharpe": holdout_res["metrics"]["Sharpe Ratio"],
                "B&H Sharpe": holdout_res["benchmark_metrics"]["Sharpe Ratio"],
                "Max DD (%)": holdout_res["metrics"]["Max Drawdown (%)"],
                "B&H DD (%)": holdout_res["benchmark_metrics"]["Max Drawdown (%)"],
                "Win (%)": holdout_res["metrics"]["Win Rate (%)"],
                "Trades": int(holdout_res["metrics"]["Total Trades"]),
            },
            {
                "Segment": f"Full ({cfg['splits']['dev_start']} -> {cfg['splits']['holdout_end']})",
                "Return (%)": full_res["metrics"]["Total Return (%)"],
                "B&H (%)": full_res["benchmark_metrics"]["Total Return (%)"],
                "Sharpe": full_res["metrics"]["Sharpe Ratio"],
                "B&H Sharpe": full_res["benchmark_metrics"]["Sharpe Ratio"],
                "Max DD (%)": full_res["metrics"]["Max Drawdown (%)"],
                "B&H DD (%)": full_res["benchmark_metrics"]["Max Drawdown (%)"],
                "Win (%)": full_res["metrics"]["Win Rate (%)"],
                "Trades": int(full_res["metrics"]["Total Trades"]),
            },
        ]
    )

    tf = full_res["targets"]
    tgt_df = pd.DataFrame(
        [
            {"Period": "Daily", "Target (%)": tf["daily"]["target_pct"], "Avg Actual (%)": tf["daily"]["avg_return_pct"], "Hits": f"{tf['daily']['hit_count']}/{tf['daily']['periods']}", "Hit Rate (%)": tf["daily"]["hit_rate_pct"]},
            {"Period": "Weekly", "Target (%)": tf["weekly"]["target_pct"], "Avg Actual (%)": tf["weekly"]["avg_return_pct"], "Hits": f"{tf['weekly']['hit_count']}/{tf['weekly']['periods']}", "Hit Rate (%)": tf["weekly"]["hit_rate_pct"]},
            {"Period": "Monthly", "Target (%)": tf["monthly"]["target_pct"], "Avg Actual (%)": tf["monthly"]["avg_return_pct"], "Hits": f"{tf['monthly']['hit_count']}/{tf['monthly']['periods']}", "Hit Rate (%)": tf["monthly"]["hit_rate_pct"]},
        ]
    )

    factor_rows = [
        {"Factor": k, "Weight": cfg["factors"]["weights"][k], "Bonus": FACTOR_METADATA[k]["is_bonus"], "Formula": FACTOR_METADATA[k]["formula"]}
        for k in FACTOR_NAMES
    ]

    ev_c = tf["limit_event_counts"]
    lim = cfg["targets_and_limits"]
    md_parts = [
        f"# Backtest Report — Factor5 Trading Decision System ({sym})",
        "",
        f"- **Product / Market:** `{sym}` — {cfg['product']['market']}",
        f"- **Bonus Cross-Asset Signal:** `{cfg['product']['credit_risk_symbol']}` / `{cfg['product']['treasury_symbol']}` credit risk-appetite z-score",
        f"- **Warmup:** 2019 (strictly excluded) | **Dev:** `{cfg['splits']['dev_start']} → {cfg['splits']['dev_end']}` | **Unseen Holdout:** `{cfg['splits']['holdout_start']} → {cfg['splits']['holdout_end']}`",
        f"- **Costs:** {cfg['costs']['commission_pct']:.2f}% commission + {cfg['costs']['slippage_bps']:.1f} bps slippage per side (~{(cfg['costs']['commission_pct']*100 + cfg['costs']['slippage_bps'])*2:.0f} bps round-trip)",
        "- **Execution:** Signal at bar `t` Close → fill at bar `t+1` Open (zero lookahead)",
        f"- **Accounting Reconciliation:** Initial `${reconciliation.get('initial_capital',0):,.2f}` + Closed P&L `${reconciliation.get('sum_closed_pnl',0):,.2f}` + Open `${reconciliation.get('open_unrealized_pnl',0):,.2f}` vs Final `${reconciliation.get('final_equity',0):,.2f}` (diff `${reconciliation.get('rounding_diff',0):+.4f}`, PASS=`{reconciliation.get('passed')}`)",
        "- **Interactive Dashboard:** Open [`dashboard.html`](dashboard.html) in any browser (zero CDN dependencies)",
        "",
        "## 1. Performance Summary",
        "",
        _df_to_md(comp_df),
        "",
        "### Benchmark-Relative Risk Metrics (Full Span)",
        "",
        f"- **Market Beta vs `{sym}`:** `{relative_risk.get('beta')}` | **Ann. Volatility:** `{full_res['metrics']['Annualized Volatility (%)']:.2f}%` vs `{full_res['benchmark_metrics']['Annualized Volatility (%)']:.2f}%` B&H",
        f"- **Monthly Upside / Downside Capture:** `{relative_risk.get('monthly_upside_capture_pct')}%` / `{relative_risk.get('monthly_downside_capture_pct')}%`",
        f"- **Ulcer Index:** `{relative_risk.get('ulcer_index')}` | **Max DD Duration:** `{relative_risk.get('max_dd_duration_days')}` trading days",
        f"- **Avg Exposure:** `{relative_risk.get('avg_exposure_pct')}%` (nonzero mean `{relative_risk.get('avg_nonzero_exposure_pct')}%`, max `{relative_risk.get('max_exposure_pct')}%`)",
        f"- **Streaks:** Longest win `{relative_risk.get('max_win_streak')}` trades | Longest loss `{relative_risk.get('max_loss_streak')}` trades",
        "",
        "![Equity and Drawdown](charts/equity_and_drawdown.png)",
        "",
        "## 2. Five Factors & Locked Weights",
        "",
        _df_to_md(pd.DataFrame(factor_rows)),
        "",
        "## 3. Profit Targets, Limits & Exit-Type Forensics",
        "",
        _df_to_md(tgt_df),
        "",
        f"- **Max loss per trade:** `-{cfg['strategy']['stop_loss_pct']:.1f}%` | **Daily pause (`-{lim['daily_loss_limit_pct']:.1f}%`):** {ev_c.get('DAILY_LOSS_LIMIT', 0)} | **Monthly pause (`-{lim['monthly_loss_limit_pct']:.1f}%`):** {ev_c.get('MONTHLY_LOSS_LIMIT', 0)} | **Circuit breaker (`-{lim['max_overall_drawdown_pct']:.1f}%`):** {full_res['metrics']['Circuit Breaker Triggered']}",
        f"- **Volatility-vetoed entry signals:** {full_res['metrics']['Vetoed Signals']} | **Total commissions:** ${full_res['metrics']['Total Commissions ($)']:,.2f}",
        "",
        _df_to_md(exit_df),
        "",
        "## 4. Profit by Year & Market Regime",
        "",
        _df_to_md(annual_df),
        "",
        _df_to_md(regime_df),
        "",
        "![Monthly Returns Heatmap](charts/monthly_returns_heatmap.png)",
        "",
        "## 5. Ablation, Correlation & Multi-Horizon Rank IC",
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
        f"- **Correlation (`^VIX` vs `volatility_regime`):** `{vix_summary.get('corr_vix_vs_vol_regime')}` (expected strongly negative)",
        f"- **Correlation (`^VIX` vs 20D Realized Vol):** `{vix_summary.get('corr_vix_vs_rv20')}`",
        f"- **Avg `^VIX` when vetoed vs otherwise:** `{vix_summary.get('avg_vix_when_vetoed')}` vs `{vix_summary.get('avg_vix_otherwise')}` ({vix_summary.get('vix_gt_30_days')} days with `VIX >= 30`)",
        "",
        "![VIX and Vol Regime](charts/vix_and_vol_regime.png)",
        "",
        "## 7. Dev-Only Parameter Plateau & Statistical Resampling",
        "",
        f"- **Block Bootstrap (2,000×, 20d blocks):** Strategy Sharpe 95% CI `{block_bootstrap.get('strategy_sharpe_ci95')}` vs B&H `{block_bootstrap.get('benchmark_sharpe_ci95')}`",
        f"- **Prob. lower Max DD than B&H:** **{block_bootstrap.get('prob_lower_drawdown_than_bh_pct', 0)}%** (median DD `{block_bootstrap.get('strategy_mdd_median_pct', 0)}%` vs `{block_bootstrap.get('benchmark_mdd_median_pct', 0)}%`)",
        f"- **Monte Carlo Trade Reshuffle (2,000×):** Reshuffled Max DD — median `{monte_carlo.get('max_dd_p50_pct', 0):.2f}%`, 5th pct (worst sequence) `{monte_carlo.get('max_dd_p5_worst_pct', 0):.2f}%`, 95th pct `{monte_carlo.get('max_dd_p95_best_pct', 0):.2f}%` (terminal equity is order-invariant under multiplicative compounding)",
        "",
        "![Dev Sensitivity and Exits](charts/dev_sensitivity_and_exits.png)",
        "",
        "![Regime and Monte Carlo](charts/regime_and_montecarlo.png)",
        "",
        "## 8. Risk-Layer Ablation & Market Stress Tests",
        "",
        _df_to_md(risk_layer_df),
        "",
        "![Rolling Sharpe](charts/rolling_sharpe.png)",
        "",
        _df_to_md(stress_df),
        "",
        "## 9. Transaction Cost Sensitivity (Full Span)",
        "",
        _df_to_md(cost_df),
        "",
        "## 10. Untuned Cross-Instrument Generalization (Same Locked SPY Weights)",
        "",
        _df_to_md(cross_df),
        "",
        "## 11. Idle Cash Yield Context (Reference Only — Core Uses 0%)",
        "",
        f"- Avg idle cash: **{cash_yield_cmp.get('avg_idle_cash_pct', 0):.1f}%**",
        f"- Core 0% idle cash return: **{cash_yield_cmp.get('core_0pct_return_pct', 0):+.2f}%**",
        f"- With `{cash_yield_cmp.get('annual_yield_pct', 4.0):.1f}%` T-bill sweep on idle cash: **{cash_yield_cmp.get('with_tbill_sweep_return_pct', 0):+.2f}%** (Sharpe **{cash_yield_cmp.get('with_tbill_sweep_sharpe', 0):.3f}**)",
        "",
        "![Composite Score and Trades](charts/composite_score_and_trades.png)",
    ]
    (out_dir / "BACKTEST_REPORT.md").write_text("\n".join(md_parts), encoding="utf-8")
    return summary
