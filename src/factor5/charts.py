"""Publication-grade Matplotlib charts (saved as PNGs under reports/charts/)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .factors import FACTOR_METADATA, FACTOR_NAMES


def _style_defaults() -> None:
    plt.rcParams.update(
        {
            "figure.dpi": 145,
            "figure.facecolor": "#FFFFFF",
            "axes.facecolor": "#FAFBFC",
            "axes.edgecolor": "#CBD5E1",
            "axes.grid": True,
            "grid.color": "#E2E8F0",
            "grid.alpha": 0.7,
            "font.family": "DejaVu Sans",
            "axes.titleweight": "bold",
        }
    )


def generate_all_charts(
    out_dir: Path,
    cfg: Dict[str, Any],
    full_res: Dict[str, Any],
    ablation_df: pd.DataFrame,
    monthly_df: pd.DataFrame,
    corr_df: pd.DataFrame,
    regime_df: pd.DataFrame,
    mc_summary: Dict[str, Any],
    vix_df: pd.DataFrame | None = None,
    dev_grid_df: pd.DataFrame | None = None,
    exit_df: pd.DataFrame | None = None,
) -> Dict[str, Path]:
    _style_defaults()
    charts_dir = out_dir / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    sym = cfg["product"]["symbol"]
    ho_ts = pd.Timestamp(cfg["splits"]["holdout_start"])
    max_dd_lim = -float(cfg["targets_and_limits"]["max_overall_drawdown_pct"])
    eq_df = full_res["equity_curve"]
    trades_df = full_res["trades"]
    paths: Dict[str, Path] = {}

    # 1. Equity Curve & Drawdown
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11.5, 7.2), sharex=True, gridspec_kw={"height_ratios": [2.25, 1]})
    ax1.plot(eq_df.index, eq_df["equity"], color="#0F62FE", lw=2.1, label="Factor5 Strategy (net of costs)")
    ax1.plot(eq_df.index, eq_df["bh_equity"], color="#64748B", lw=1.4, ls="--", label=f"{sym} Buy & Hold")
    ax1.axvspan(ho_ts, eq_df.index[-1], color="#F59E0B", alpha=0.14, label="Unseen Holdout (2025-2026)")
    ax1.axvline(ho_ts, color="#B45309", ls=":", lw=1.4)
    ax1.set_title(f"Factor5 Equity Curve — {sym} (Dev 2020-2024 vs Unseen Holdout 2025-2026)", fontsize=13)
    ax1.set_ylabel("Portfolio Value ($)")
    ax1.yaxis.set_major_formatter("${x:,.0f}")
    ax1.legend(loc="upper left", frameon=True)

    bh_dd = ((eq_df["bh_equity"] - eq_df["bh_equity"].cummax()) / eq_df["bh_equity"].cummax()) * 100.0
    ax2.fill_between(eq_df.index, eq_df["drawdown_pct"], 0, color="#DC2626", alpha=0.30, label="Factor5 Drawdown")
    ax2.plot(eq_df.index, bh_dd, color="#64748B", lw=1.1, ls="--", label=f"{sym} B&H Drawdown")
    ax2.axhline(max_dd_lim, color="#991B1B", ls=":", lw=1.3, label=f"Circuit Breaker ({max_dd_lim:.0f}%)")
    ax2.axvspan(ho_ts, eq_df.index[-1], color="#F59E0B", alpha=0.14)
    ax2.set_ylabel("Drawdown (%)")
    ax2.set_xlabel("Date")
    ax2.xaxis.set_major_locator(mdates.YearLocator())
    ax2.legend(loc="lower left", frameon=True, fontsize=8.5)
    fig.tight_layout()
    p = charts_dir / "equity_and_drawdown.png"
    fig.savefig(p)
    plt.close(fig)
    paths["equity_and_drawdown"] = p

    # 2. Monthly Returns Heatmap
    pivot = monthly_df.pivot(index="year", columns="month", values="strategy_return_pct").reindex(columns=range(1, 13))
    data = pivot.values
    vmax = max(float(np.nanmax(np.abs(data))), 5.0)
    fig, ax = plt.subplots(figsize=(11.2, 4.4))
    im = ax.imshow(data, cmap="RdYlGn", vmin=-vmax, vmax=vmax, aspect="auto")
    ax.set_xticks(range(12))
    ax.set_xticklabels(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
    ax.set_yticks(range(len(pivot.index)))
    ax.set_yticklabels([str(y) for y in pivot.index])
    ax.grid(False)
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            val = data[i, j]
            if not np.isnan(val):
                color = "#FFFFFF" if abs(val) > vmax * 0.72 else "#0F172A"
                ax.text(j, i, f"{val:+.1f}%", ha="center", va="center", fontsize=8, fontweight="bold", color=color)
    ax.set_title(f"Monthly Strategy Returns (%) — {sym}", fontsize=12.5)
    fig.colorbar(im, ax=ax, label="Return (%)")
    fig.tight_layout()
    p = charts_dir / "monthly_returns_heatmap.png"
    fig.savefig(p)
    plt.close(fig)
    paths["monthly_returns_heatmap"] = p

    # 3. Factor Ablation (Leave-One-Out + Equal Weight)
    sub = ablation_df[ablation_df["variant"].str.startswith(("ALL_5", "EQUAL_", "DROP_"))].copy()
    x = np.arange(len(sub))
    w = 0.37
    fig, ax = plt.subplots(figsize=(11.5, 5.2))
    ax.bar(x - w / 2, sub["dev_sharpe"], w, color="#0F62FE", label="Dev (2020-2024)")
    ax.bar(x + w / 2, sub["holdout_sharpe"], w, color="#F97316", label="Unseen Holdout (2025-2026)")
    ax.axhline(0, color="#334155", lw=0.9)
    short_labels = []
    for vid in sub["variant"]:
        if vid == "ALL_5_LOCKED":
            short_labels.append("All 5\n(Locked)")
        elif vid == "EQUAL_WEIGHT_5":
            short_labels.append("All 5\n(Equal 20%)")
        else:
            fname = vid.replace("DROP_", "")
            short_labels.append(f"Drop\n{FACTOR_METADATA[fname]['short']}")
    ax.set_xticks(x)
    ax.set_xticklabels(short_labels, fontsize=8.8)
    ax.set_ylabel("Sharpe Ratio")
    ax.set_title("Factor Ablation — Sharpe Ratio (Locked vs Equal-Weight vs Leave-One-Out)", fontsize=12.5)
    ax.legend(frameon=True)
    for rect_set in ax.containers:
        for rect in rect_set:
            h = rect.get_height()
            va = "bottom" if h >= 0 else "top"
            offset = 0.02 if h >= 0 else -0.02
            ax.text(rect.get_x() + rect.get_width() / 2, h + offset, f"{h:.2f}", ha="center", va=va, fontsize=7.3)
    fig.tight_layout()
    p = charts_dir / "factor_ablation.png"
    fig.savefig(p)
    plt.close(fig)
    paths["factor_ablation"] = p

    # 4. Factor Correlation Matrix (Orthogonality Check)
    short_names = [FACTOR_METADATA[k]["short"] for k in FACTOR_NAMES]
    cmat = corr_df.reindex(index=list(FACTOR_NAMES), columns=list(FACTOR_NAMES)).values
    fig, ax = plt.subplots(figsize=(6.8, 5.6))
    im = ax.imshow(cmat, cmap="coolwarm", vmin=-1, vmax=1)
    ax.set_xticks(range(len(short_names)))
    ax.set_xticklabels(short_names, rotation=25, ha="right", fontsize=9)
    ax.set_yticks(range(len(short_names)))
    ax.set_yticklabels(short_names, fontsize=9)
    ax.grid(False)
    for i in range(len(short_names)):
        for j in range(len(short_names)):
            val = cmat[i, j]
            color = "#FFFFFF" if abs(val) > 0.55 else "#0F172A"
            ax.text(j, i, f"{val:+.2f}", ha="center", va="center", fontsize=9, fontweight="bold", color=color)
    ax.set_title("5-Factor Correlation Matrix (Dev 2020-2024)", fontsize=12)
    fig.colorbar(im, ax=ax, label="Pearson r")
    fig.tight_layout()
    p = charts_dir / "factor_correlation.png"
    fig.savefig(p)
    plt.close(fig)
    paths["factor_correlation"] = p

    # 5. Composite Score & Trade Entries/Exits
    ent_th = float(cfg["strategy"]["entry_threshold"])
    ex_th = float(cfg["strategy"]["exit_threshold"])
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11.5, 6.8), sharex=True, gridspec_kw={"height_ratios": [1.8, 1]})
    ax1.plot(eq_df.index, eq_df["close"], color="#1E293B", lw=1.3, label=f"{sym} Close")
    if not trades_df.empty:
        en_dates = pd.to_datetime(trades_df["entry_date"])
        ex_dates = pd.to_datetime(trades_df["exit_date"])
        ax1.scatter(en_dates, trades_df["entry_price"], marker="^", s=46, color="#16A34A", zorder=4, label="BUY Entry")
        colors = ["#DC2626" if x < 0 else "#0F62FE" for x in trades_df["pnl_dollars"]]
        ax1.scatter(ex_dates, trades_df["exit_price"], marker="v", s=46, c=colors, zorder=4, label="SELL Exit (blue=win, red=loss)")
    ax1.axvspan(ho_ts, eq_df.index[-1], color="#F59E0B", alpha=0.12)
    ax1.set_title(f"{sym} Trade Signals & Composite 5-Factor Score", fontsize=12.5)
    ax1.set_ylabel("Price ($)")
    ax1.legend(loc="upper left", frameon=True, fontsize=8.5)

    ax2.plot(eq_df.index, eq_df["score"], color="#4F46E5", lw=1.1, label="Composite Score")
    ax2.axhline(ent_th, color="#16A34A", ls="--", lw=1.1, label=f"Entry (+{ent_th:.2f})")
    ax2.axhline(ex_th, color="#DC2626", ls="--", lw=1.1, label=f"Exit ({ex_th:.2f})")
    ax2.fill_between(eq_df.index, eq_df["score"], ent_th, where=(eq_df["score"] >= ent_th), color="#16A34A", alpha=0.16)
    ax2.fill_between(eq_df.index, eq_df["score"], ex_th, where=(eq_df["score"] <= ex_th), color="#DC2626", alpha=0.14)
    ax2.axvspan(ho_ts, eq_df.index[-1], color="#F59E0B", alpha=0.12)
    ax2.set_ylabel("Score [-1, +1]")
    ax2.set_xlabel("Date")
    ax2.set_ylim(-1.05, 1.05)
    ax2.xaxis.set_major_locator(mdates.YearLocator())
    ax2.legend(loc="lower left", frameon=True, fontsize=8)
    fig.tight_layout()
    p = charts_dir / "composite_score_and_trades.png"
    fig.savefig(p)
    plt.close(fig)
    paths["composite_score_and_trades"] = p

    # 6. Market Regime Breakdown & Monte Carlo Max Drawdown Distribution
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.8))
    if not regime_df.empty:
        rx = np.arange(len(regime_df))
        rw = 0.36
        ax1.bar(rx - rw / 2, regime_df["strategy_ann_ret_pct"], rw, color="#0F62FE", label="Factor5")
        ax1.bar(rx + rw / 2, regime_df["benchmark_ann_ret_pct"], rw, color="#94A3B8", label=f"{sym} B&H")
        ax1.axhline(0, color="#334155", lw=0.8)
        ax1.set_xticks(rx)
        ax1.set_xticklabels([r.replace(" (", "\n(") for r in regime_df["regime"]], fontsize=8)
        ax1.set_ylabel("Annualized Mean Return (%)")
        ax1.set_title("Performance by Market Regime", fontsize=11.5)
        ax1.legend(frameon=True, fontsize=8.5)

    dist = mc_summary.get("mdd_distribution", [])
    if dist:
        ax2.hist(dist, bins=28, color="#6366F1", alpha=0.72, edgecolor="#FFFFFF")
        ax2.axvline(mc_summary["max_dd_p50_pct"], color="#0F172A", lw=1.6, ls="--", label=f"Median ({mc_summary['max_dd_p50_pct']:.1f}%)")
        ax2.axvline(mc_summary["max_dd_p5_worst_pct"], color="#DC2626", lw=1.6, ls=":", label=f"5th Pct ({mc_summary['max_dd_p5_worst_pct']:.1f}%)")
        ax2.axvline(max_dd_lim, color="#991B1B", lw=1.5, ls="-", label=f"Limit ({max_dd_lim:.0f}%)")
        ax2.set_xlabel("Reshuffled Max Drawdown (%)")
        ax2.set_ylabel("Simulated Paths")
        ax2.set_title("Monte Carlo Trade-Sequence Risk (2,000 runs)", fontsize=11.5)
        ax2.legend(frameon=True, fontsize=8)
    fig.tight_layout()
    p = charts_dir / "regime_and_montecarlo.png"
    fig.savefig(p)
    plt.close(fig)
    paths["regime_and_montecarlo"] = p

    # 7. External CBOE ^VIX vs Causal Internal Volatility Regime Factor
    if vix_df is not None and not vix_df.empty:
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11.5, 6.4), sharex=True, gridspec_kw={"height_ratios": [1.5, 1]})
        ax1.plot(vix_df.index, vix_df["vix_close"], color="#DC2626", lw=1.25, label="CBOE ^VIX (Implied Vol)")
        ax1.axhline(30.0, color="#991B1B", ls="--", lw=1.0, label="Panic Threshold (VIX=30)")
        veto_mask = vix_df["vetoed"] == 1
        if veto_mask.any():
            ax1.scatter(vix_df.index[veto_mask], vix_df.loc[veto_mask, "vix_close"], color="#F59E0B", s=16, zorder=4, label="Risk/Vol Veto Blocked Entry")
        ax1.axvspan(ho_ts, vix_df.index[-1], color="#F59E0B", alpha=0.10)
        ax1.set_title("External Cross-Check: CBOE ^VIX vs Causal Volatility Regime Factor", fontsize=12.5)
        ax1.set_ylabel("^VIX Index")
        ax1.legend(loc="upper right", frameon=True, fontsize=8.5)

        ax2.plot(vix_df.index, vix_df["vol_regime"], color="#0F62FE", lw=1.15, label="Internal volatility_regime [-1, +1]")
        ax2.axhline(float(cfg["strategy"]["vol_veto_threshold"]), color="#991B1B", ls=":", lw=1.2, label=f"Vol Veto ({cfg['strategy']['vol_veto_threshold']:.2f})")
        ax2.fill_between(vix_df.index, vix_df["vol_regime"], float(cfg["strategy"]["vol_veto_threshold"]), where=(vix_df["vol_regime"] < float(cfg["strategy"]["vol_veto_threshold"])), color="#DC2626", alpha=0.18)
        ax2.axvspan(ho_ts, vix_df.index[-1], color="#F59E0B", alpha=0.10)
        ax2.set_ylabel("Factor Score")
        ax2.set_xlabel("Date")
        ax2.set_ylim(-1.08, 1.08)
        ax2.xaxis.set_major_locator(mdates.YearLocator())
        ax2.legend(loc="lower right", frameon=True, fontsize=8.5)
        fig.tight_layout()
        p = charts_dir / "vix_and_vol_regime.png"
        fig.savefig(p)
        plt.close(fig)
        paths["vix_and_vol_regime"] = p

    # 8. Dev-Only Parameter Plateau Heatmap & Exit-Type Forensics
    if dev_grid_df is not None and not dev_grid_df.empty and exit_df is not None and not exit_df.empty:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.8), gridspec_kw={"width_ratios": [1.2, 1]})
        piv = dev_grid_df.pivot(index="stop_loss_pct", columns="entry_threshold", values="dev_sharpe")
        mat = piv.values
        vmax = max(abs(float(np.nanmin(mat))), abs(float(np.nanmax(mat))), 0.5)
        im = ax1.imshow(mat, cmap="RdYlGn", vmin=-vmax, vmax=vmax, aspect="auto")
        ax1.set_xticks(range(len(piv.columns)))
        ax1.set_xticklabels([f"{c:.2f}" for c in piv.columns], fontsize=8.5)
        ax1.set_yticks(range(len(piv.index)))
        ax1.set_yticklabels([f"{r:.1f}%" for r in piv.index], fontsize=8.5)
        ax1.set_xlabel("Entry Score Threshold")
        ax1.set_ylabel("Hard Stop-Loss (%)")
        ax1.grid(False)
        lock_et = float(cfg["strategy"]["entry_threshold"])
        lock_sl = float(cfg["strategy"]["stop_loss_pct"])
        for i, rval in enumerate(piv.index):
            for j, cval in enumerate(piv.columns):
                val = mat[i, j]
                is_locked = abs(float(rval) - lock_sl) < 1e-6 and abs(float(cval) - lock_et) < 1e-6
                txt = f"{val:.2f}*" if is_locked else f"{val:.2f}"
                ax1.text(j, i, txt, ha="center", va="center", fontsize=8.2, fontweight="bold" if is_locked else "normal", color="#0F172A")
                if is_locked:
                    rect = plt.Rectangle((j - 0.48, i - 0.48), 0.96, 0.96, fill=False, edgecolor="#0F172A", linewidth=2.2)
                    ax1.add_patch(rect)
        ax1.set_title("Dev-Only Sharpe Plateau (* = Locked Config)", fontsize=11.3)
        fig.colorbar(im, ax=ax1, label="Dev Sharpe")

        ex_colors = {"TRAILING_STOP": "#16A34A", "SIGNAL": "#0F62FE", "STOP_LOSS": "#DC2626", "CIRCUIT_BREAKER": "#7F1D1D"}
        colors = [ex_colors.get(k, "#64748B") for k in exit_df["exit_type"]]
        bars = ax2.bar(exit_df["exit_type"], exit_df["avg_pnl_pct"], color=colors, width=0.55)
        ax2.axhline(0, color="#334155", lw=0.9)
        ax2.set_ylabel("Average Trade P&L (%)")
        ax2.set_title("Exit-Type Forensics (Full Span)", fontsize=11.3)
        for rect, cnt, days in zip(bars, exit_df["count"], exit_df["avg_hold_days"]):
            h = rect.get_height()
            va = "bottom" if h >= 0 else "top"
            off = 0.15 if h >= 0 else -0.15
            ax2.text(rect.get_x() + rect.get_width() / 2, h + off, f"{h:+.2f}%\nn={cnt}, {days:.0f}d", ha="center", va=va, fontsize=8, fontweight="bold")
        pad = max(abs(float(exit_df["avg_pnl_pct"].max())), abs(float(exit_df["avg_pnl_pct"].min())), 3.0) * 0.35
        ax2.set_ylim(float(exit_df["avg_pnl_pct"].min()) - pad, float(exit_df["avg_pnl_pct"].max()) + pad)
        fig.tight_layout()
        p = charts_dir / "dev_sensitivity_and_exits.png"
        fig.savefig(p)
        plt.close(fig)
        paths["dev_sensitivity_and_exits"] = p

    return paths
