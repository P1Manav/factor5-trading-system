"""Five strictly causal factors (each scaled to [-1, +1]) plus correlation & IC diagnostics.

Zero-lookahead guarantee: every indicator at date t uses ONLY data observed at or before date t Close.
"""
from __future__ import annotations

from typing import Any, Dict

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

FACTOR_NAMES = (
    "trend_regime",
    "pullback_rsi",
    "volatility_regime",
    "volume_conviction",
    "credit_stress_spread",
)

FACTOR_METADATA: Dict[str, Dict[str, str]] = {
    "trend_regime": {
        "label": "Trend Regime",
        "short": "Trend",
        "formula": "0.40*tanh((SMA50/SMA200-1)/0.05) + 0.35*tanh((C/SMA200-1)/0.07) + 0.25*tanh(slope20(SMA50)/0.03)",
        "rationale": "Identifies structural bull/bear regimes so capital rides persistence and avoids falling knives.",
        "is_bonus": "No",
    },
    "pullback_rsi": {
        "label": "Pullback Timing (RSI-14)",
        "short": "Pullback RSI",
        "formula": "clip((50 - WilderRSI(14)) / 25, -1, 1)",
        "rationale": "Contrarian timing oscillator that favors orderly pullbacks over stretched overbought spikes.",
        "is_bonus": "No",
    },
    "volatility_regime": {
        "label": "Volatility Regime",
        "short": "Vol Regime",
        "formula": "clip(1 - 2 * causal_pct_rank_252(RV20), -1, 1)",
        "rationale": "Down-weights chaotic high-volatility environments where whipsaws and left-tail crashes cluster.",
        "is_bonus": "No",
    },
    "volume_conviction": {
        "label": "Volume Conviction",
        "short": "Volume Flow",
        "formula": "tanh(sum20(sign(ret) * C * V) / sum20(C * V) / 0.25)",
        "rationale": "Tests whether advancing sessions draw heavier dollar-volume participation than declining ones.",
        "is_bonus": "No",
    },
    "credit_stress_spread": {
        "label": "Credit Risk Appetite (HYG/IEF) [BONUS]",
        "short": "Credit HYG/IEF*",
        "formula": "tanh(zscore126(log_roc20(HYG / IEF)) / 1.5)",
        "rationale": (
            "Cross-asset factor sourced from bond markets: high-yield corporate credit (HYG) vs 7-10Y US Treasuries (IEF). "
            "Credit desks routinely reprice default and liquidity stress ahead of equity drawdowns."
        ),
        "is_bonus": "Yes",
    },
}


def wilder_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Strictly causal Wilder RSI using exponential smoothing alpha = 1 / period."""
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    rsi = rsi.where(avg_loss > 0, 100.0)
    rsi = rsi.where(avg_gain > 0, 0.0).where((avg_gain + avg_loss) > 0, 50.0)
    return rsi


def compute_factors(
    asset_df: pd.DataFrame,
    aux_df: pd.DataFrame,
    params: Dict[str, Any] | None = None,
) -> pd.DataFrame:
    """Compute all 5 strictly causal factor scores in [-1, +1] plus diagnostic helper columns."""
    p = {
        "sma_fast": 50,
        "sma_slow": 200,
        "sma_slope_window": 20,
        "rsi_period": 14,
        "vol_window": 20,
        "vol_lookback": 252,
        "volume_window": 20,
        "credit_roc_window": 20,
        "credit_zscore_window": 126,
    }
    if params:
        p.update(params)

    close = asset_df["Close"].astype(float)
    volume = asset_df["Volume"].astype(float)
    ret = close.pct_change()

    # 1. Trend Regime
    sma_fast = close.rolling(p["sma_fast"], min_periods=p["sma_fast"]).mean()
    sma_slow = close.rolling(p["sma_slow"], min_periods=p["sma_slow"]).mean()
    ma_spread = (sma_fast - sma_slow) / sma_slow.replace(0.0, np.nan)
    price_vs_slow = (close - sma_slow) / sma_slow.replace(0.0, np.nan)
    fast_slope = sma_fast.pct_change(p["sma_slope_window"])
    trend_regime = (
        0.40 * np.tanh(ma_spread / 0.05)
        + 0.35 * np.tanh(price_vs_slow / 0.07)
        + 0.25 * np.tanh(fast_slope / 0.03)
    ).clip(-1.0, 1.0)

    # 2. Pullback Timing (RSI-14)
    rsi_14 = wilder_rsi(close, period=p["rsi_period"])
    pullback_rsi = ((50.0 - rsi_14) / 25.0).clip(-1.0, 1.0)

    # 3. Volatility Regime (strictly causal trailing percentile rank)
    rv_20 = ret.rolling(p["vol_window"], min_periods=p["vol_window"]).std() * np.sqrt(252.0)

    def _causal_pct_rank(arr: np.ndarray) -> float:
        last = arr[-1]
        if np.isnan(last):
            return np.nan
        valid = arr[~np.isnan(arr)]
        if len(valid) < 20:
            return np.nan
        return float(np.sum(valid <= last) / len(valid))

    vol_pct = rv_20.rolling(p["vol_lookback"], min_periods=60).apply(_causal_pct_rank, raw=True)
    volatility_regime = (1.0 - 2.0 * vol_pct).clip(-1.0, 1.0)

    # 4. Volume Conviction (signed dollar-volume imbalance)
    dollar_vol = close * volume
    signed_dv = np.sign(ret.fillna(0.0)) * dollar_vol
    dv_sum = dollar_vol.rolling(p["volume_window"], min_periods=p["volume_window"]).sum()
    dv_imb = signed_dv.rolling(p["volume_window"], min_periods=p["volume_window"]).sum() / dv_sum.replace(0.0, np.nan)
    volume_conviction = np.tanh(dv_imb / 0.25).clip(-1.0, 1.0)

    # 5. BONUS: Cross-Asset Credit Stress Spread (HYG / IEF)
    ratio = (
        aux_df["HYG_Close"].astype(float) / aux_df["IEF_Close"].astype(float)
    ).replace([np.inf, -np.inf], np.nan)
    log_ratio_roc = np.log(ratio / ratio.shift(p["credit_roc_window"]))
    roc_mean = log_ratio_roc.rolling(p["credit_zscore_window"], min_periods=40).mean()
    roc_std = log_ratio_roc.rolling(p["credit_zscore_window"], min_periods=40).std().replace(0.0, np.nan)
    credit_z = (log_ratio_roc - roc_mean) / roc_std
    credit_stress_spread = np.tanh(credit_z / 1.5).clip(-1.0, 1.0)

    return pd.DataFrame(
        {
            "trend_regime": trend_regime,
            "pullback_rsi": pullback_rsi,
            "volatility_regime": volatility_regime,
            "volume_conviction": volume_conviction,
            "credit_stress_spread": credit_stress_spread,
            "_sma_slow": sma_slow,
            "_rsi_14": rsi_14,
            "_rv_20_ann_pct": rv_20 * 100.0,
            "_vol_pct_rank": vol_pct * 100.0,
            "_hyg_ief_ratio": ratio,
        },
        index=asset_df.index,
    )


def compute_factor_diagnostics(
    asset_df: pd.DataFrame,
    factors_df: pd.DataFrame,
    start_date: str,
    end_date: str,
    horizons: tuple[int, ...] = (5, 20, 60, 120),
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute factor correlation matrix and multi-horizon forward-return Rank IC (diagnostic only)."""
    mask = (factors_df.index >= pd.Timestamp(start_date)) & (factors_df.index <= pd.Timestamp(end_date))
    f_sub = factors_df.loc[mask, list(FACTOR_NAMES)].dropna()
    corr_df = f_sub.corr().round(3)

    ic_rows = []
    for name in FACTOR_NAMES:
        row: Dict[str, Any] = {"factor": name}
        for h in horizons:
            fwd_ret = asset_df["Close"].pct_change(h).shift(-h)
            joined = pd.concat([factors_df.loc[mask, name], fwd_ret.loc[mask]], axis=1).dropna()
            if len(joined) < 30:
                row[f"ic_{h}d"] = 0.0
                if h == 20:
                    row["p_val_20d"] = 1.0
                    row["q_icir_20d"] = 0.0
                    row["samples"] = int(len(joined))
                continue
            rho, pval = spearmanr(joined.iloc[:, 0], joined.iloc[:, 1])
            row[f"ic_{h}d"] = round(float(rho), 4)
            if h == 20:
                row["p_val_20d"] = round(float(pval), 4)
                q_ics = []
                for _, qgrp in joined.groupby([joined.index.year, joined.index.quarter]):
                    if len(qgrp) >= 15 and qgrp.iloc[:, 0].nunique() > 3:
                        qr, _ = spearmanr(qgrp.iloc[:, 0], qgrp.iloc[:, 1])
                        if not np.isnan(qr):
                            q_ics.append(float(qr))
                ic_mean = float(np.mean(q_ics)) if q_ics else 0.0
                ic_std = float(np.std(q_ics, ddof=1)) if len(q_ics) > 1 else 0.0
                row["q_icir_20d"] = round((ic_mean / ic_std) if ic_std > 0 else 0.0, 3)
                row["samples"] = int(len(joined))
        ic_rows.append(row)
    ic_df = pd.DataFrame(ic_rows)
    return corr_df, ic_df
