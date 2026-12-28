"""Command-line interface for Factor5: run, demo, and explain subcommands."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

import pandas as pd

from .analytics import (
    compute_cash_yield_comparison,
    compute_period_returns,
    compute_regime_breakdown,
    run_ablation_suite,
    run_block_bootstrap,
    run_cost_sensitivity,
    run_cross_instrument_check,
    run_monte_carlo_trades,
)
from .config import apply_overrides, load_config
from .data import load_aligned_data
from .decision_engine import DecisionEngine, format_waterfall
from .engine import BacktestEngine
from .factors import compute_factor_diagnostics, compute_factors
from .report import write_all_outputs
from .stress import run_stress_suite


def _resolve_root() -> Path:
    return Path.cwd()


def cmd_run(args: argparse.Namespace) -> int:
    root = _resolve_root()
    cfg = load_config(root / args.config)
    cfg = apply_overrides(
        cfg,
        symbol=args.symbol,
        entry_threshold=args.entry_threshold,
        exit_threshold=args.exit_threshold,
        stop_loss_pct=args.stop_loss,
        max_drawdown_pct=args.max_dd,
        cost_multiplier=args.cost_mult,
        weights_override=args.weights,
    )
    asset_df, aux_df = load_aligned_data(cfg, root_dir=root)
    factors_df = compute_factors(asset_df, aux_df, cfg["factors"]["params"])

    eng = BacktestEngine(cfg)
    dev_s, dev_e = cfg["splits"]["dev_start"], cfg["splits"]["dev_end"]
    ho_s, ho_e = cfg["splits"]["holdout_start"], cfg["splits"]["holdout_end"]

    dev_res = eng.run(asset_df, factors_df, dev_s, dev_e)
    ho_res = eng.run(asset_df, factors_df, ho_s, ho_e)
    full_res = eng.run(asset_df, factors_df, dev_s, ho_e)

    init_cap = float(cfg["strategy"]["initial_capital"])
    diag_cfg = cfg.get("diagnostics", {})
    seed = int(diag_cfg.get("random_seed", 42))

    annual_df, monthly_df = compute_period_returns(full_res["equity_curve"], init_cap)
    ablation_df = run_ablation_suite(cfg, asset_df, factors_df)
    cost_df = run_cost_sensitivity(cfg, asset_df, factors_df)
    stress_df = run_stress_suite(cfg, asset_df, aux_df, factors_df)
    regime_df = compute_regime_breakdown(full_res["equity_curve"], factors_df)
    corr_df, ic_df = compute_factor_diagnostics(asset_df, factors_df, dev_s, dev_e)
    cross_df = run_cross_instrument_check(cfg, root_dir=root)
    block_bs = run_block_bootstrap(full_res["equity_curve"], iterations=int(diag_cfg.get("bootstrap_iterations", 2000)), seed=seed)
    mc = run_monte_carlo_trades(full_res["trades"], init_cap, iterations=int(diag_cfg.get("monte_carlo_iterations", 2000)), seed=seed)
    cash_cmp = compute_cash_yield_comparison(full_res["equity_curve"], init_cap, annual_yield_pct=float(diag_cfg.get("cash_yield_annual_pct", 4.0)))

    out_dir = root / args.out
    write_all_outputs(
        out_dir=out_dir,
        cfg=cfg,
        dev_res=dev_res,
        holdout_res=ho_res,
        full_res=full_res,
        annual_df=annual_df,
        monthly_df=monthly_df,
        ablation_df=ablation_df,
        cost_df=cost_df,
        stress_df=stress_df,
        regime_df=regime_df,
        corr_df=corr_df,
        ic_df=ic_df,
        cross_df=cross_df,
        block_bootstrap=block_bs,
        monte_carlo=mc,
        cash_yield_cmp=cash_cmp,
    )

    sym = cfg["product"]["symbol"]
    print(f"\n=== FACTOR5 TRADING DECISION SYSTEM ({sym}) ===")
    for label, res in [("DEV (2020-2024)", dev_res), ("UNSEEN HOLDOUT (2025-2026)", ho_res), ("FULL (2020-2026)", full_res)]:
        m, b = res["metrics"], res["benchmark_metrics"]
        print(
            f"  {label:<28} | Ret: {m['Total Return (%)']:+6.2f}% (B&H {b['Total Return (%)']:+6.2f}%) "
            f"| Sharpe: {m['Sharpe Ratio']:5.3f} (B&H {b['Sharpe Ratio']:5.3f}) "
            f"| MaxDD: {m['Max Drawdown (%)']:6.2f}% (B&H {b['Max Drawdown (%)']:6.2f}%) "
            f"| Win: {m['Win Rate (%)']:4.1f}% | Trades: {int(m['Total Trades'])}"
        )
    print(f"\n  [OK] Interactive Dashboard : {out_dir / 'dashboard.html'}")
    print(f"  [OK] Markdown Report       : {out_dir / 'BACKTEST_REPORT.md'}")
    print(f"  [OK] Charts (6 PNGs)       : {out_dir / 'charts'}")
    return 0


def cmd_explain(args: argparse.Namespace) -> int:
    root = _resolve_root()
    cfg = load_config(root / args.config)
    cfg = apply_overrides(cfg, symbol=args.symbol, weights_override=args.weights)
    asset_df, aux_df = load_aligned_data(cfg, root_dir=root)
    factors_df = compute_factors(asset_df, aux_df, cfg["factors"]["params"])

    target = pd.Timestamp(args.date)
    if target not in asset_df.index:
        nearest = asset_df.index[asset_df.index <= target]
        if len(nearest) == 0:
            raise ValueError(f"Date {args.date} precedes dataset start {asset_df.index[0].date()}")
        target = nearest[-1]
        print(f"[INFO] Non-trading date; showing prior session {target.date()}")

    de = DecisionEngine(
        weights=cfg["factors"]["weights"],
        entry_threshold=cfg["strategy"]["entry_threshold"],
        exit_threshold=cfg["strategy"]["exit_threshold"],
        vol_veto_threshold=cfg["strategy"]["vol_veto_threshold"],
    )
    dec = de.decide(factors_df.loc[target], in_position=bool(args.in_position))
    print(format_waterfall(target.strftime("%Y-%m-%d"), float(asset_df.loc[target, "Close"]), dec, de.weights))
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    root = _resolve_root()
    out_dir = root / args.out
    summary_path = out_dir / "summary.json"
    if not summary_path.exists():
        run_ns = argparse.Namespace(
            config=args.config, out=args.out, symbol=None,
            entry_threshold=None, exit_threshold=None, stop_loss=None,
            max_dd=None, cost_mult=None, weights=None,
        )
        cmd_run(run_ns)

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    trades = pd.read_csv(out_dir / "trades.csv")
    ablation = pd.read_csv(out_dir / "ablation.csv")
    stress = pd.read_csv(out_dir / "stress_tests.csv")
    cross = pd.read_csv(out_dir / "cross_instrument.csv")

    print("=" * 76)
    print("  FACTOR5 TRADING DECISION SYSTEM — GUIDED DEMO")
    print("=" * 76)
    for label, mk, bk in [
        ("DEV 2020-2024", summary["dev_metrics"], summary["dev_benchmark"]),
        ("HOLDOUT (UNSEEN)", summary["holdout_metrics"], summary["holdout_benchmark"]),
        ("FULL 2020-2026", summary["full_metrics"], summary["full_benchmark"]),
    ]:
        print(
            f"  [{label:<16}] Ret {mk['Total Return (%)']:+6.2f}% (B&H {bk['Total Return (%)']:+6.2f}%) "
            f"| Sharpe {mk['Sharpe Ratio']:5.3f} | MaxDD {mk['Max Drawdown (%)']:6.2f}% "
            f"| Win {mk['Win Rate (%)']:4.1f}% | Trades {int(mk['Total Trades'])}"
        )

    print("\n--- SAMPLE COVID-ERA & STOP-LOSS TRADES ---")
    for _, r in trades.head(3).iterrows():
        print(f"  #{int(r['trade_id'])} {r['entry_date']} -> {r['exit_date']} | {r['pnl_pct']:+.2f}% | {r['exit_type']}")
        print(f"     IN : {r['entry_reason']}")
        print(f"     OUT: {r['exit_reason']}")

    print("\n--- ABLATION HIGHLIGHTS (SHARPE) ---")
    print(ablation[ablation["variant"].str.startswith(("ALL_5", "EQUAL_", "DROP_"))][["variant", "dev_sharpe", "holdout_sharpe", "dev_sharpe_delta", "holdout_sharpe_delta"]].to_string(index=False))

    print("\n--- STRESS TESTS (DEV) ---")
    print(stress[["scenario", "total_return_pct", "sharpe", "max_dd_pct", "circuit_breaker"]].to_string(index=False))

    print("\n--- UNTUNED CROSS-INSTRUMENT CHECK ---")
    print(cross.to_string(index=False))

    print(f"\n[OK] Open {out_dir / 'dashboard.html'} in a browser for the interactive walkthrough.")
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="factor5", description="Factor5 Trading Decision System CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Run full backtest, diagnostics, charts, and HTML dashboard")
    p_run.add_argument("--config", default="config/strategy.yaml")
    p_run.add_argument("--out", default="reports")
    p_run.add_argument("--symbol", default=None, help="Override instrument symbol (e.g. QQQ, IWM)")
    p_run.add_argument("--entry-threshold", type=float, default=None)
    p_run.add_argument("--exit-threshold", type=float, default=None)
    p_run.add_argument("--stop-loss", type=float, default=None)
    p_run.add_argument("--max-dd", type=float, default=None)
    p_run.add_argument("--cost-mult", type=float, default=None)
    p_run.add_argument("--weights", default=None, help="Comma-separated overrides: trend_regime=0.3,pullback_rsi=0.2")
    p_run.set_defaults(func=cmd_run)

    p_exp = sub.add_parser("explain", help="Print ASCII 5-factor waterfall for any trading date")
    p_exp.add_argument("--config", default="config/strategy.yaml")
    p_exp.add_argument("--date", required=True, help="Date YYYY-MM-DD")
    p_exp.add_argument("--symbol", default=None)
    p_exp.add_argument("--weights", default=None)
    p_exp.add_argument("--in-position", action="store_true", help="Evaluate exit/hold rules as if long")
    p_exp.set_defaults(func=cmd_explain)

    p_demo = sub.add_parser("demo", help="Print crisp guided demo summary")
    p_demo.add_argument("--config", default="config/strategy.yaml")
    p_demo.add_argument("--out", default="reports")
    p_demo.set_defaults(func=cmd_demo)

    args = parser.parse_args(argv)
    return int(args.func(args))
