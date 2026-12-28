"""Dual-theme (graphite dark + clean light) publication charts for Factor5."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

from .factors import FACTOR_METADATA, FACTOR_NAMES


PALETTES = {
    "dark": {
        "bg": "#19191b",
        "axes": "#19191b",
        "grid": "#2a2a2e",
        "spine": "#2f2f34",
        "text": "#ededed",
        "sub": "#a1a1a6",
        "muted": "#85858b",
        "accent": "#4f8df9",
        "secondary": "#73737a",
        "holdout_fill": "#c99a4e",
        "holdout_line": "#c99a4e",
        "pos": "#4cc38a",
        "neg": "#e5484d",
        "warn": "#d4a259",
        "heat_neg": "#7f272b",
        "heat_mid": "#232325",
        "heat_pos": "#1f6145",
        "corr_neg": "#3a5a8c",
        "corr_mid": "#232325",
        "corr_pos": "#9a5d32",
    },
    "light": {
        "bg": "#ffffff",
        "axes": "#ffffff",
        "grid": "#ebebee",
        "spine": "#dedee2",
        "text": "#171717",
        "sub": "#525252",
        "muted": "#737373",
        "accent": "#2563eb",
        "secondary": "#8a8a91",
        "holdout_fill": "#b5842e",
        "holdout_line": "#9a6f20",
        "pos": "#16a34a",
        "neg": "#dc2626",
        "warn": "#b5842e",
        "heat_neg": "#e5989b",
        "heat_mid": "#f4f4f5",
        "heat_pos": "#74c69d",
        "corr_neg": "#6b93c9",
        "corr_mid": "#f4f4f5",
        "corr_pos": "#d49a6a",
    },
}


def _apply_theme(pal: Dict[str, str]) -> None:
    plt.rcParams.update(
        {
            "figure.dpi": 150,
            "figure.facecolor": pal["bg"],
            "savefig.facecolor": pal["bg"],
            "axes.facecolor": pal["axes"],
            "axes.edgecolor": pal["spine"],
            "axes.linewidth": 0.8,
            "axes.grid": True,
            "axes.axisbelow": True,
            "grid.color": pal["grid"],
            "grid.linewidth": 0.7,
            "grid.alpha": 1.0,
            "text.color": pal["text"],
            "axes.labelcolor": pal["sub"],
            "xtick.color": pal["muted"],
            "ytick.color": pal["muted"],
            "xtick.labelsize": 8.2,
            "ytick.labelsize": 8.2,
            "axes.labelsize": 8.8,
            "axes.titlesize": 10.8,
            "axes.titleweight": "normal",
            "axes.titlepad": 10,
            "axes.titlelocation": "left",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "legend.frameon": False,
            "legend.fontsize": 8.0,
            "legend.labelcolor": pal["sub"],
            "font.family": "DejaVu Sans",
        }
    )


def _render_suite(
    target_dir: Path,
    theme: str,
    cfg: Dict[str, Any],
    full_res: Dict[str, Any],
    ablation_df: pd.DataFrame,
    monthly_df: pd.DataFrame,
    corr_df: pd.DataFrame,
    regime_df: pd.DataFrame,
    mc_summary: Dict[str, Any],
    vix_df: pd.DataFrame | None,
    dev_grid_df: pd.DataFrame | None,
    exit_df: pd.DataFrame | None,
) -> Dict[str, Path]:
    pal = PALETTES[theme]
    _apply_theme(pal)
    target_dir.mkdir(parents=True, exist_ok=True)

    sym = cfg["product"]["symbol"]
    ho_ts = pd.Timestamp(cfg["splits"]["holdout_start"])
    max_dd_lim = -float(cfg["targets_and_limits"]["max_overall_drawdown_pct"])
    eq_df = full_res["equity_curve"]
    trades_df = full_res["trades"]
    paths: Dict[str, Path] = {}

    # 1. Equity Curve & Drawdown (Hero chart)
    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(11.2, 5.8), sharex=True, gridspec_kw={"height_ratios": [2.2, 1], "hspace": 0.14}
    )
    ax1.plot(eq_df.index, eq_df["equity"], color=pal["accent"], lw=1.9, label="Factor5 net of costs")
    if "em_equity" in eq_df.columns:
        avg_exp = float(eq_df["exposure_pct"].mean())
        ax1.plot(eq_df.index, eq_df["em_equity"], color=pal["warn"], lw=1.25, ls="-.", alpha=0.92, label=f"Exposure-matched ({avg_exp:.1f}% {sym})")
    ax1.plot(eq_df.index, eq_df["bh_equity"], color=pal["secondary"], lw=1.15, ls="--", label=f"{sym} buy and hold")
    ax1.axvspan(ho_ts, eq_df.index[-1], color=pal["holdout_fill"], alpha=0.09, label="Holdout 2025–2026 (seen)")
    ax1.axvline(ho_ts, color=pal["holdout_line"], ls=":", lw=1.0, alpha=0.8)
    ax1.set_title(f"Portfolio value and drawdown — {sym} (2020–2026, total return)")
    ax1.set_ylabel("Value ($)")
    ax1.yaxis.set_major_formatter("${x:,.0f}")
    ax1.legend(loc="upper left", ncol=2)

    bh_dd = ((eq_df["bh_equity"] - eq_df["bh_equity"].cummax()) / eq_df["bh_equity"].cummax()) * 100.0
    ax2.fill_between(eq_df.index, eq_df["drawdown_pct"], 0, color=pal["neg"], alpha=0.22, label="Factor5 drawdown")
    ax2.plot(eq_df.index, eq_df["drawdown_pct"], color=pal["neg"], lw=0.9, alpha=0.85)
    ax2.plot(eq_df.index, bh_dd, color=pal["secondary"], lw=1.0, ls="--", label=f"{sym} B&H drawdown")
    ax2.axhline(max_dd_lim, color=pal["warn"], ls=":", lw=1.1, label=f"Limit ({max_dd_lim:.0f}%)")
    ax2.axvspan(ho_ts, eq_df.index[-1], color=pal["holdout_fill"], alpha=0.09)
    ax2.set_ylabel("Drawdown (%)")
    ax2.set_ylim(-40.5, 1.5)
    ax2.xaxis.set_major_locator(mdates.YearLocator())
    ax2.legend(loc="lower right", ncol=3)
    fig.subplots_adjust(left=0.085, right=0.975, top=0.92, bottom=0.08)
    p = target_dir / "equity_and_drawdown.png"
    fig.savefig(p)
    plt.close(fig)
    paths["equity_and_drawdown"] = p

    # 2. Monthly Returns Heatmap
    pivot = monthly_df.pivot(index="year", columns="month", values="strategy_return_pct").reindex(columns=range(1, 13))
    data = pivot.values
    vmax = max(float(np.nanmax(np.abs(data))), 5.0)
    cmap_m = LinearSegmentedColormap.from_list("f5m", [pal["heat_neg"], pal["heat_mid"], pal["heat_pos"]])
    fig, ax = plt.subplots(figsize=(10.6, 3.6))
    im = ax.imshow(data, cmap=cmap_m, vmin=-vmax, vmax=vmax, aspect="auto")
    ax.set_xticks(range(12))
    ax.set_xticklabels(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
    ax.set_yticks(range(len(pivot.index)))
    ax.set_yticklabels([str(y) for y in pivot.index])
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            val = data[i, j]
            if not np.isnan(val):
                tc = pal["text"] if (theme == "dark" or abs(val) < vmax * 0.72) else "#111111"
                ax.text(j, i, f"{val:+.1f}%", ha="center", va="center", fontsize=7.6, color=tc)
    ax.set_title(f"Monthly returns (%) — {sym}")
    cbar = fig.colorbar(im, ax=ax, pad=0.02, aspect=22)
    cbar.outline.set_visible(False)
    cbar.ax.tick_params(labelsize=7.5, colors=pal["muted"])
    fig.tight_layout()
    p = target_dir / "monthly_returns_heatmap.png"
    fig.savefig(p)
    plt.close(fig)
    paths["monthly_returns_heatmap"] = p

    # 3. Factor Ablation
    sub = ablation_df[ablation_df["variant"].str.startswith(("ALL_5", "EQUAL_", "DROP_"))].copy()
    x = np.arange(len(sub))
    w = 0.36
    fig, ax = plt.subplots(figsize=(11.0, 4.3))
    ax.bar(x - w / 2, sub["dev_sharpe"], w, color=pal["accent"], label="Dev 2020–2024")
    ax.bar(x + w / 2, sub["holdout_sharpe"], w, color=pal["warn"], label="Holdout 2025–2026 (seen)")
    ax.axhline(0, color=pal["spine"], lw=0.9)
    short_labels = []
    for vid in sub["variant"]:
        if vid == "ALL_5_LOCKED":
            short_labels.append("All 5\nlocked")
        elif vid == "EQUAL_WEIGHT_5":
            short_labels.append("Equal\n20% each")
        else:
            fname = vid.replace("DROP_", "")
            short_labels.append(f"Drop\n{FACTOR_METADATA[fname]['short']}")
    ax.set_xticks(x)
    ax.set_xticklabels(short_labels, fontsize=8.1)
    ax.set_ylabel("Sharpe ratio")
    ax.set_title("Leave-one-out Sharpe ablation — dev vs holdout (seen)")
    ax.legend(loc="upper left", ncol=2)
    for rect_set in ax.containers:
        for rect in rect_set:
            h = rect.get_height()
            va = "bottom" if h >= 0 else "top"
            off = 0.025 if h >= 0 else -0.025
            ax.text(rect.get_x() + rect.get_width() / 2, h + off, f"{h:.2f}", ha="center", va=va, fontsize=7.0, color=pal["sub"])
    fig.tight_layout()
    p = target_dir / "factor_ablation.png"
    fig.savefig(p)
    plt.close(fig)
    paths["factor_ablation"] = p

    # 4. Factor Correlation Matrix
    short_names = [FACTOR_METADATA[k]["short"] for k in FACTOR_NAMES]
    cmat = corr_df.reindex(index=list(FACTOR_NAMES), columns=list(FACTOR_NAMES)).values
    cmap_c = LinearSegmentedColormap.from_list("f5c", [pal["corr_neg"], pal["corr_mid"], pal["corr_pos"]])
    fig, ax = plt.subplots(figsize=(6.2, 4.7))
    im = ax.imshow(cmat, cmap=cmap_c, vmin=-1, vmax=1)
    ax.set_xticks(range(len(short_names)))
    ax.set_xticklabels(short_names, rotation=22, ha="right", fontsize=8.2)
    ax.set_yticks(range(len(short_names)))
    ax.set_yticklabels(short_names, fontsize=8.2)
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    for i in range(len(short_names)):
        for j in range(len(short_names)):
            val = cmat[i, j]
            ax.text(j, i, f"{val:+.2f}", ha="center", va="center", fontsize=8.4, color=pal["text"])
    ax.set_title("Factor correlation matrix (dev)")
    cbar = fig.colorbar(im, ax=ax, pad=0.03, aspect=20)
    cbar.outline.set_visible(False)
    cbar.ax.tick_params(labelsize=7.5, colors=pal["muted"])
    fig.tight_layout()
    p = target_dir / "factor_correlation.png"
    fig.savefig(p)
    plt.close(fig)
    paths["factor_correlation"] = p

    # 5. Composite Score & Trade Markers
    ent_th = float(cfg["strategy"]["entry_threshold"])
    ex_th = float(cfg["strategy"]["exit_threshold"])
    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(11.2, 5.4), sharex=True, gridspec_kw={"height_ratios": [1.8, 1], "hspace": 0.14}
    )
    ax1.plot(eq_df.index, eq_df["close"], color=pal["text"], lw=1.15, alpha=0.88, label=f"{sym} close")
    if not trades_df.empty:
        ax1.scatter(pd.to_datetime(trades_df["entry_date"]), trades_df["entry_price"], marker="^", s=34, color=pal["pos"], zorder=4, label="Entry")
        colors = [pal["neg"] if x < 0 else pal["accent"] for x in trades_df["pnl_dollars"]]
        ax1.scatter(pd.to_datetime(trades_df["exit_date"]), trades_df["exit_price"], marker="v", s=34, c=colors, zorder=4, label="Exit (accent win, red loss)")
    ax1.axvspan(ho_ts, eq_df.index[-1], color=pal["holdout_fill"], alpha=0.08)
    ax1.set_title(f"{sym} executions and composite factor score")
    ax1.set_ylabel("Price ($)")
    ax1.legend(loc="upper left", ncol=3)

    ax2.plot(eq_df.index, eq_df["score"], color=pal["accent"], lw=1.05, label="Composite score")
    ax2.axhline(ent_th, color=pal["pos"], ls="--", lw=0.95, alpha=0.85, label=f"Entry (+{ent_th:.2f})")
    ax2.axhline(ex_th, color=pal["neg"], ls="--", lw=0.95, alpha=0.85, label=f"Exit ({ex_th:.2f})")
    ax2.fill_between(eq_df.index, eq_df["score"], ent_th, where=(eq_df["score"] >= ent_th), color=pal["pos"], alpha=0.14)
    ax2.fill_between(eq_df.index, eq_df["score"], ex_th, where=(eq_df["score"] <= ex_th), color=pal["neg"], alpha=0.14)
    ax2.axvspan(ho_ts, eq_df.index[-1], color=pal["holdout_fill"], alpha=0.08)
    ax2.set_ylabel("Score")
    ax2.set_ylim(-1.05, 1.05)
    ax2.xaxis.set_major_locator(mdates.YearLocator())
    ax2.legend(loc="lower left", ncol=3)
    fig.subplots_adjust(left=0.08, right=0.975, top=0.92, bottom=0.08)
    p = target_dir / "composite_score_and_trades.png"
    fig.savefig(p)
    plt.close(fig)
    paths["composite_score_and_trades"] = p

    # 6. Regime Breakdown & Monte Carlo Sequence Risk
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.1))
    if not regime_df.empty:
        rx = np.arange(len(regime_df))
        rw = 0.36
        ax1.bar(rx - rw / 2, regime_df["strategy_ann_ret_pct"], rw, color=pal["accent"], label="Factor5")
        ax1.bar(rx + rw / 2, regime_df["benchmark_ann_ret_pct"], rw, color=pal["secondary"], label=f"{sym} B&H")
        ax1.axhline(0, color=pal["spine"], lw=0.9)
        ax1.set_xticks(rx)
        ax1.set_xticklabels([r.replace(" (", "\n(") for r in regime_df["regime"]], fontsize=7.6)
        ax1.set_ylabel("Annualized return (%)")
        ax1.set_title("Return by market regime")
        ax1.legend(loc="lower left", ncol=2)

    dist = mc_summary.get("mdd_distribution", [])
    if dist:
        ax2.hist(dist, bins=26, color=pal["accent"], alpha=0.58, edgecolor=pal["bg"], lw=0.6)
        ax2.axvline(mc_summary["max_dd_p50_pct"], color=pal["text"], lw=1.3, ls="--", label=f"Median ({mc_summary['max_dd_p50_pct']:.1f}%)")
        ax2.axvline(mc_summary["max_dd_p5_worst_pct"], color=pal["neg"], lw=1.3, ls=":", label=f"5th pct ({mc_summary['max_dd_p5_worst_pct']:.1f}%)")
        ax2.axvline(max_dd_lim, color=pal["warn"], lw=1.3, ls="-", label=f"Limit ({max_dd_lim:.0f}%)")
        ax2.set_xlabel("Reshuffled max drawdown (%)")
        ax2.set_ylabel("Paths")
        ax2.set_title("Monte Carlo sequence risk (2,000 runs)")
        ax2.legend(loc="upper left")
    fig.tight_layout(w_pad=2.4)
    p = target_dir / "regime_and_montecarlo.png"
    fig.savefig(p)
    plt.close(fig)
    paths["regime_and_montecarlo"] = p

    # 7. External CBOE ^VIX vs Causal Volatility Regime Factor
    if vix_df is not None and not vix_df.empty:
        fig, (ax1, ax2) = plt.subplots(
            2, 1, figsize=(11.2, 5.1), sharex=True, gridspec_kw={"height_ratios": [1.45, 1], "hspace": 0.14}
        )
        ax1.plot(vix_df.index, vix_df["vix_close"], color=pal["neg"], lw=1.1, label="CBOE ^VIX")
        ax1.axhline(30.0, color=pal["warn"], ls="--", lw=0.95, label="VIX 30")
        veto_mask = vix_df["vetoed"] == 1
        if veto_mask.any():
            ax1.scatter(vix_df.index[veto_mask], vix_df.loc[veto_mask, "vix_close"], color=pal["warn"], s=14, zorder=4, label="Entry vetoed")
        ax1.axvspan(ho_ts, vix_df.index[-1], color=pal["holdout_fill"], alpha=0.08)
        ax1.set_title("External check: CBOE ^VIX vs causal volatility regime")
        ax1.set_ylabel("^VIX")
        ax1.legend(loc="upper right", ncol=3)

        vth = float(cfg["strategy"]["vol_veto_threshold"])
        ax2.plot(vix_df.index, vix_df["vol_regime"], color=pal["accent"], lw=1.05, label="volatility_regime")
        ax2.axhline(vth, color=pal["neg"], ls=":", lw=1.1, label=f"Veto ({vth:.2f})")
        ax2.fill_between(vix_df.index, vix_df["vol_regime"], vth, where=(vix_df["vol_regime"] < vth), color=pal["neg"], alpha=0.18)
        ax2.axvspan(ho_ts, vix_df.index[-1], color=pal["holdout_fill"], alpha=0.08)
        ax2.set_ylabel("Factor")
        ax2.set_ylim(-1.08, 1.08)
        ax2.xaxis.set_major_locator(mdates.YearLocator())
        ax2.legend(loc="lower right", ncol=2)
        fig.subplots_adjust(left=0.075, right=0.975, top=0.92, bottom=0.08)
        p = target_dir / "vix_and_vol_regime.png"
        fig.savefig(p)
        plt.close(fig)
        paths["vix_and_vol_regime"] = p

    # 8. Dev-Only Parameter Plateau & Exit Forensics
    if dev_grid_df is not None and not dev_grid_df.empty and exit_df is not None and not exit_df.empty:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.2), gridspec_kw={"width_ratios": [1.15, 1]})
        piv = dev_grid_df.pivot(index="stop_loss_pct", columns="entry_threshold", values="dev_sharpe")
        mat = piv.values
        vmax = max(abs(float(np.nanmin(mat))), abs(float(np.nanmax(mat))), 0.5)
        cmap_p = LinearSegmentedColormap.from_list("f5p", [pal["heat_neg"], pal["heat_mid"], pal["heat_pos"]])
        im = ax1.imshow(mat, cmap=cmap_p, vmin=-vmax, vmax=vmax, aspect="auto")
        ax1.set_xticks(range(len(piv.columns)))
        ax1.set_xticklabels([f"{c:.2f}" for c in piv.columns], fontsize=8.0)
        ax1.set_yticks(range(len(piv.index)))
        ax1.set_yticklabels([f"{r:.1f}%" for r in piv.index], fontsize=8.0)
        ax1.set_xlabel("Entry threshold")
        ax1.set_ylabel("Stop-loss (%)")
        ax1.grid(False)
        for sp in ax1.spines.values():
            sp.set_visible(False)
        lock_et = float(cfg["strategy"]["entry_threshold"])
        lock_sl = float(cfg["strategy"]["stop_loss_pct"])
        for i, rval in enumerate(piv.index):
            for j, cval in enumerate(piv.columns):
                val = mat[i, j]
                is_locked = abs(float(rval) - lock_sl) < 1e-6 and abs(float(cval) - lock_et) < 1e-6
                txt = f"{val:.2f}*" if is_locked else f"{val:.2f}"
                ax1.text(j, i, txt, ha="center", va="center", fontsize=8.0, fontweight="bold" if is_locked else "normal", color=pal["text"])
                if is_locked:
                    ax1.add_patch(plt.Rectangle((j - 0.48, i - 0.48), 0.96, 0.96, fill=False, edgecolor=pal["text"], linewidth=1.6))
        ax1.set_title("Dev Sharpe plateau (* locked)")
        cbar = fig.colorbar(im, ax=ax1, pad=0.03, aspect=20)
        cbar.outline.set_visible(False)
        cbar.ax.tick_params(labelsize=7.5, colors=pal["muted"])

        ex_colors = {"TRAILING_STOP": pal["pos"], "SIGNAL": pal["accent"], "STOP_LOSS": pal["neg"], "CIRCUIT_BREAKER": pal["warn"]}
        colors = [ex_colors.get(k, pal["secondary"]) for k in exit_df["exit_type"]]
        bars = ax2.bar([e.replace("_", " ").title() for e in exit_df["exit_type"]], exit_df["avg_pnl_pct"], color=colors, width=0.52)
        ax2.axhline(0, color=pal["spine"], lw=0.9)
        ax2.set_ylabel("Avg trade P&L (%)")
        ax2.set_title("Exit-type forensics (full span)")
        for rect, cnt, days in zip(bars, exit_df["count"], exit_df["avg_hold_days"]):
            h = rect.get_height()
            va = "bottom" if h >= 0 else "top"
            off = 0.16 if h >= 0 else -0.16
            ax2.text(rect.get_x() + rect.get_width() / 2, h + off, f"{h:+.2f}%\nn={cnt} · {days:.0f}d", ha="center", va=va, fontsize=7.6, color=pal["sub"])
        pad = max(abs(float(exit_df["avg_pnl_pct"].max())), abs(float(exit_df["avg_pnl_pct"].min())), 3.0) * 0.36
        ax2.set_ylim(float(exit_df["avg_pnl_pct"].min()) - pad, float(exit_df["avg_pnl_pct"].max()) + pad)
        fig.tight_layout(w_pad=2.4)
        p = target_dir / "dev_sensitivity_and_exits.png"
        fig.savefig(p)
        plt.close(fig)
        paths["dev_sensitivity_and_exits"] = p

    # 9. Rolling 252-Day Sharpe Ratio
    sr = eq_df["equity"].pct_change()
    br = eq_df["bh_equity"].pct_change()
    r_strat = (sr.rolling(252).mean() / sr.rolling(252).std().replace(0, np.nan)) * np.sqrt(252.0)
    r_bh = (br.rolling(252).mean() / br.rolling(252).std().replace(0, np.nan)) * np.sqrt(252.0)
    fig, ax = plt.subplots(figsize=(11.2, 3.4))
    ax.plot(eq_df.index, r_strat, color=pal["accent"], lw=1.6, label="Factor5 rolling 252D Sharpe")
    ax.plot(eq_df.index, r_bh, color=pal["secondary"], lw=1.15, ls="--", label=f"{sym} B&H rolling 252D Sharpe")
    ax.axhline(0, color=pal["spine"], lw=0.9)
    ax.axvspan(ho_ts, eq_df.index[-1], color=pal["holdout_fill"], alpha=0.09, label="Holdout (seen)")
    ax.set_title("Rolling 1-year Sharpe ratio")
    ax.set_ylabel("Sharpe")
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.legend(loc="upper left", ncol=3)
    fig.subplots_adjust(left=0.075, right=0.975, top=0.88, bottom=0.14)
    p = target_dir / "rolling_sharpe.png"
    fig.savefig(p)
    plt.close(fig)
    paths["rolling_sharpe"] = p

    return paths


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
) -> Dict[str, Dict[str, Path]]:
    """Render both light (README/report) and dark (dashboard) chart suites.

    Returns {"light": {...}, "dark": {...}}.
    """
    light_paths = _render_suite(
        out_dir / "charts", "light", cfg, full_res, ablation_df, monthly_df, corr_df, regime_df, mc_summary, vix_df, dev_grid_df, exit_df
    )
    dark_paths = _render_suite(
        out_dir / "charts_dark", "dark", cfg, full_res, ablation_df, monthly_df, corr_df, regime_df, mc_summary, vix_df, dev_grid_df, exit_df
    )
    return {"light": light_paths, "dark": dark_paths}
