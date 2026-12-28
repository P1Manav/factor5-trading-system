# Backtest Report — Factor5 Trading Decision System (SPY)

- **Product / Market:** `SPY` — US Equities (NYSE Arca)
- **Bonus Cross-Asset Signal:** `HYG` / `IEF` credit risk-appetite z-score
- **Warmup:** 2019 (strictly excluded) | **Dev:** `2020-01-01 → 2024-12-31` | **Unseen Holdout:** `2025-01-01 → 2026-12-24`
- **Costs:** 0.05% commission + 3.0 bps slippage per side (~16 bps round-trip)
- **Execution:** Signal at bar `t` Close → fill at bar `t+1` Open (zero lookahead)
- **Accounting Reconciliation:** Initial `$100,000.00` + Closed P&L `$14,774.34` + Open `$0.00` vs Final `$114,774.33` (diff `$-0.0100`, PASS=`True`)
- **Interactive Dashboard:** Open [`dashboard.html`](dashboard.html) in any browser (zero CDN dependencies)

## 1. Performance Summary

| Segment | Return (%) | B&H (%) | Sharpe | B&H Sharpe | Max DD (%) | B&H DD (%) | Win (%) | Trades |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Dev (2020-01-01 -> 2024-12-31) | 9.18 | 81.00 | 0.343 | 0.667 | -11.45 | -34.10 | 48.15 | 27 |
| UNSEEN Holdout (2025-01-01 -> 2026-12-24) | 5.08 | 25.49 | 0.570 | 0.761 | -3.69 | -19.00 | 71.43 | 7 |
| Full (2020-01-01 -> 2026-12-24) | 14.77 | 128.61 | 0.398 | 0.687 | -11.45 | -34.10 | 52.94 | 34 |

### Benchmark-Relative Risk Metrics (Full Span)

- **Market Beta vs `SPY`:** `0.117` | **Ann. Volatility:** `5.34%` vs `20.19%` B&H
- **Monthly Upside / Downside Capture:** `20.9%` / `24.9%`
- **Ulcer Index:** `4.73` | **Max DD Duration:** `664` trading days
- **Avg Exposure:** `30.4%` (nonzero mean `57.1%`, max `73.0%`)
- **Streaks:** Longest win `4` trades | Longest loss `6` trades

![Equity and Drawdown](charts/equity_and_drawdown.png)

## 2. Five Factors & Locked Weights

| Factor | Weight | Bonus | Formula |
| --- | --- | --- | --- |
| trend_regime | 0.25 | No | 0.40*tanh((SMA50/SMA200-1)/0.05) + 0.35*tanh((C/SMA200-1)/0.07) + 0.25*tanh(slope20(SMA50)/0.03) |
| pullback_rsi | 0.15 | No | clip((50 - WilderRSI(14)) / 25, -1, 1) |
| volatility_regime | 0.20 | No | clip(1 - 2 * causal_pct_rank_252(RV20), -1, 1) |
| volume_conviction | 0.15 | No | tanh(sum20(sign(ret) * C * V) / sum20(C * V) / 0.25) |
| credit_stress_spread | 0.25 | Yes | tanh(zscore126(log_roc20(HYG / IEF)) / 1.5) |

## 3. Profit Targets, Limits & Exit-Type Forensics

| Period | Target (%) | Avg Actual (%) | Hits | Hit Rate (%) |
| --- | --- | --- | --- | --- |
| Daily | 0.35 | 0.01 | 200/1754 | 11.40 |
| Weekly | 1.00 | 0.04 | 31/364 | 8.52 |
| Monthly | 2.50 | 0.18 | 8/83 | 9.64 |

- **Max loss per trade:** `-2.5%` | **Daily pause (`-1.5%`):** 5 | **Monthly pause (`-5.0%`):** 1 | **Circuit breaker (`-12.0%`):** False
- **Volatility-vetoed entry signals:** 47 | **Total commissions:** $2,003.98

| exit_type | count | share_pct | avg_pnl_pct | total_pnl_usd | avg_hold_days | same_day_exits |
| --- | --- | --- | --- | --- | --- | --- |
| STOP_LOSS | 16 | 47.10 | -2.68 | -25181.24 | 8.70 | 2 |
| TRAILING_STOP | 10 | 29.40 | 4.83 | 27659.17 | 84.10 | 0 |
| SIGNAL | 8 | 23.50 | 2.68 | 12296.41 | 46.40 | 0 |

## 4. Profit by Year & Market Regime

| year | strategy_return_pct | benchmark_return_pct | excess_return_pct | max_drawdown_pct | end_equity |
| --- | --- | --- | --- | --- | --- |
| 2020 | -1.68 | 15.47 | -17.14 | -8.67 | 98323.30 |
| 2021 | 9.27 | 27.04 | -17.77 | -6.80 | 107433.69 |
| 2022 | -4.25 | -19.48 | 15.23 | -6.50 | 102867.60 |
| 2023 | -0.82 | 24.29 | -25.11 | -11.45 | 102023.76 |
| 2024 | 7.01 | 23.30 | -16.29 | -8.06 | 109177.41 |
| 2025 | 2.61 | 16.35 | -13.74 | -4.53 | 112027.60 |
| 2026 | 2.45 | 8.55 | -6.10 | -2.46 | 114774.33 |

| regime | days | share_pct | strategy_ann_ret_pct | benchmark_ann_ret_pct | strategy_sharpe | benchmark_sharpe | avg_exposure_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Bull (Calm) | 1090 | 62.10 | 3.51 | 19.91 | 0.569 | 1.609 | 44.00 |
| Bull (Volatile) | 287 | 16.40 | 1.97 | 49.56 | 0.371 | 2.729 | 18.70 |
| Bear / Grind (Low-Med Vol) | 100 | 5.70 | -6.66 | -13.85 | -3.012 | -0.725 | 0.50 |
| Bear / Crisis (High Vol) | 278 | 15.80 | 0.00 | -36.69 | 0.000 | -0.951 | 0.00 |

![Monthly Returns Heatmap](charts/monthly_returns_heatmap.png)

## 5. Ablation, Correlation & Multi-Horizon Rank IC

| variant | label | dev_return_pct | dev_sharpe | dev_max_dd_pct | dev_win_rate_pct | dev_trades | holdout_return_pct | holdout_sharpe | holdout_max_dd_pct | holdout_win_rate_pct | holdout_trades | dev_sharpe_delta | holdout_sharpe_delta |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ALL_5_LOCKED | Full 5-Factor (Locked Weights) | 9.18 | 0.343 | -11.45 | 48.10 | 27 | 5.08 | 0.570 | -3.69 | 71.40 | 7 | 0.000 | 0.000 |
| EQUAL_WEIGHT_5 | Full 5-Factor (Equal 20% Each) | 14.58 | 0.531 | -7.84 | 56.50 | 23 | 8.10 | 0.934 | -3.74 | 80.00 | 5 | 0.188 | 0.364 |
| DROP_trend_regime | Leave-Out: trend_regime | -6.02 | -0.326 | -12.09 | 31.20 | 16 | 6.25 | 0.798 | -4.12 | 75.00 | 8 | -0.669 | 0.228 |
| DROP_pullback_rsi | Leave-Out: pullback_rsi | -5.22 | -0.187 | -12.05 | 31.80 | 22 | 4.01 | 0.437 | -4.47 | 55.60 | 9 | -0.530 | -0.133 |
| DROP_volatility_regime | Leave-Out: volatility_regime | -4.98 | -0.181 | -12.18 | 19.10 | 21 | 18.50 | 1.500 | -3.85 | 77.80 | 9 | -0.524 | 0.930 |
| DROP_volume_conviction | Leave-Out: volume_conviction | 23.88 | 0.772 | -7.87 | 53.90 | 26 | 10.01 | 1.000 | -2.53 | 75.00 | 8 | 0.429 | 0.430 |
| DROP_credit_stress_spread | Leave-Out: credit_stress_spread | 18.45 | 0.579 | -9.70 | 54.50 | 22 | 0.91 | 0.112 | -4.04 | 44.40 | 9 | 0.236 | -0.458 |
| ONLY_trend_regime | Standalone: trend_regime | 27.52 | 0.656 | -11.76 | 40.70 | 27 | -1.76 | -0.087 | -6.57 | 36.40 | 11 | 0.313 | -0.657 |
| ONLY_pullback_rsi | Standalone: pullback_rsi | 26.03 | 0.624 | -10.64 | 54.40 | 57 | -6.54 | -0.502 | -11.48 | 50.00 | 28 | 0.281 | -1.072 |
| ONLY_volatility_regime | Standalone: volatility_regime | 21.44 | 0.700 | -8.71 | 54.50 | 22 | 2.94 | 0.344 | -3.62 | 50.00 | 8 | 0.357 | -0.226 |
| ONLY_volume_conviction | Standalone: volume_conviction | 1.88 | 0.098 | -12.58 | 32.00 | 25 | 12.08 | 1.198 | -2.83 | 77.80 | 9 | -0.245 | 0.628 |
| ONLY_credit_stress_spread | Standalone: credit_stress_spread | -0.10 | 0.024 | -12.50 | 38.70 | 31 | 10.51 | 0.930 | -5.36 | 50.00 | 16 | -0.319 | 0.360 |

![Factor Ablation](charts/factor_ablation.png)

![Factor Correlation](charts/factor_correlation.png)

### Multi-Horizon Forward Rank IC (Dev Diagnostic Only)

| factor | ic_5d | ic_20d | p_val_20d | q_icir_20d | samples | ic_60d | ic_120d |
| --- | --- | --- | --- | --- | --- | --- | --- |
| trend_regime | -0.087 | -0.141 | 0.00 | -1.823 | 1258 | -0.021 | 0.049 |
| pullback_rsi | 0.099 | 0.197 | 0.00 | 2.249 | 1258 | 0.177 | 0.083 |
| volatility_regime | -0.025 | -0.088 | 0.00 | -1.011 | 1258 | -0.010 | 0.070 |
| volume_conviction | -0.074 | -0.184 | 0.00 | -1.501 | 1258 | -0.104 | -0.051 |
| credit_stress_spread | -0.058 | -0.051 | 0.07 | -0.116 | 1258 | -0.085 | -0.128 |

## 6. External CBOE `^VIX` Cross-Check

- **Correlation (`^VIX` vs `volatility_regime`):** `-0.49` (expected strongly negative)
- **Correlation (`^VIX` vs 20D Realized Vol):** `0.803`
- **Avg `^VIX` when vetoed vs otherwise:** `23.7` vs `20.6` (150 days with `VIX >= 30`)

![VIX and Vol Regime](charts/vix_and_vol_regime.png)

## 7. Dev-Only Parameter Plateau & Statistical Resampling

- **Block Bootstrap (2,000×, 20d blocks):** Strategy Sharpe 95% CI `[-0.358, 1.097]` vs B&H `[-0.024, 1.436]`
- **Prob. lower Max DD than B&H:** **98.9%** (median DD `-11.29%` vs `-31.43%`)
- **Monte Carlo Trade Reshuffle (2,000×):** Reshuffled Max DD — median `-7.05%`, 5th pct (worst sequence) `-11.00%`, 95th pct `-4.57%` (terminal equity is order-invariant under multiplicative compounding)

![Dev Sensitivity and Exits](charts/dev_sensitivity_and_exits.png)

![Regime and Monte Carlo](charts/regime_and_montecarlo.png)

## 8. Risk-Layer Ablation & Market Stress Tests

| configuration | return_pct | sharpe | max_dd_pct | ann_vol_pct | win_rate_pct | trades |
| --- | --- | --- | --- | --- | --- | --- |
| Full Risk Layer (Locked) | 14.77 | 0.398 | -11.45 | 5.34 | 52.90 | 34 |
| No Volatility Veto | 13.17 | 0.359 | -11.32 | 5.35 | 51.40 | 35 |
| No Hard Stop (25% wide) | 14.66 | 0.912 | -3.30 | 2.18 | 83.30 | 12 |
| No Loss Pauses / Breaker | 14.77 | 0.398 | -11.45 | 5.34 | 52.90 | 34 |
| Unrisked Signals (95% Fixed, No Stops) | 84.96 | 0.948 | -14.07 | 9.83 | 83.30 | 12 |

![Rolling Sharpe](charts/rolling_sharpe.png)

| scenario | description | total_return_pct | sharpe | max_dd_pct | win_rate_pct | circuit_breaker | trades |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline (Dev 2020-2024) | Unshocked historical SPY + HYG/IEF data | 9.18 | 0.343 | -11.45 | 48.10 | 0 | 27 |
| Volatility Shock (2.2x, 40d) | Sudden 2.2x dispersion spike for 40 sessions | -5.70 | -0.246 | -12.61 | 27.80 | 1 | 18 |
| Equity Crash (-25%, 15d) | Acute multiplicative crash over 3 trading weeks | 6.79 | 0.272 | -11.32 | 48.00 | 0 | 25 |
| Overnight Gap-Down (-10%) | Tests conservative Open-gap stop-loss fill | 6.94 | 0.256 | -11.17 | 48.00 | 0 | 25 |
| Credit Freeze (HYG -15%, 15d) | Bond market distress testing bonus credit factor | 11.31 | 0.415 | -8.67 | 52.00 | 0 | 25 |
| Stagflation Grind (6 months) | -0.08%/day slow bleed across 126 sessions | 8.30 | 0.320 | -10.03 | 50.00 | 0 | 26 |

## 9. Transaction Cost Sensitivity (Full Span)

| cost_multiplier | commission_pct_side | slippage_bps_side | round_trip_bps | total_return_pct | sharpe | max_dd_pct | commissions_usd | trades |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0x | 0.00 | 0.00 | 0.00 | 18.02 | 0.475 | -10.97 | 0.00 | 34 |
| 0.5x | 0.03 | 1.50 | 8.00 | 16.35 | 0.436 | -11.20 | 1008.76 | 34 |
| 1x | 0.05 | 3.00 | 16.00 | 14.77 | 0.398 | -11.45 | 2003.98 | 34 |
| 2x | 0.10 | 6.00 | 32.00 | 11.58 | 0.320 | -11.91 | 3948.79 | 34 |
| 4x | 0.20 | 12.00 | 64.00 | -5.91 | -0.204 | -12.21 | 4081.55 | 18 |

## 10. Untuned Cross-Instrument Generalization (Same Locked SPY Weights)

| symbol | role | return_pct | bh_return_pct | sharpe | bh_sharpe | max_dd_pct | bh_max_dd_pct | win_rate_pct | trades |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SPY | Primary | 14.77 | 128.61 | 0.398 | 0.687 | -11.45 | -34.10 | 52.90 | 34 |
| QQQ | Untuned Check | 41.76 | 217.30 | 0.715 | 0.780 | -9.03 | -35.62 | 42.50 | 47 |
| IWM | Untuned Check | 7.18 | 60.64 | 0.290 | 0.398 | -12.12 | -41.07 | 30.80 | 13 |

## 11. Idle Cash Yield Context (Reference Only — Core Uses 0%)

- Avg idle cash: **69.6%**
- Core 0% idle cash return: **+14.77%**
- With `4.0%` T-bill sweep on idle cash: **+38.79%** (Sharpe **0.910**)

![Composite Score and Trades](charts/composite_score_and_trades.png)