# Backtest Report — Factor5 Trading Decision System (SPY)

- **Product / Market:** `SPY` — US Equities (NYSE Arca) (total-return OHLC scaled by `Adj Close / Close`)
- **Cross-Asset Signal:** `HYG` / `IEF` total-return ratio momentum z-score (note: mixes credit spread risk with interest-rate/duration risk)
- **Splits:** Warmup `2019` | Dev `2020-01-01 → 2024-12-31` | Holdout `2025-01-01 → 2026-12-24` (already seen during prior checks; not retuned after viewing)
- **Costs:** `0.05%` commission + `3.0` bps slippage per side (`16` bps round-trip)
- **Execution:** Signal at bar `t` close fills at bar `t+1` open (zero lookahead)
- **Accounting Check:** Initial `$100,000.00` + closed P&L `$18,556.72` + open `$0.00` vs final `$118,556.75` (rounding diff `$+0.0300`, PASS=`True`)
- **Interactive View:** [`dashboard.html`](dashboard.html)

## 1. Performance Summary (Strategy vs Exposure-Matched vs Buy & Hold)

The **exposure-matched (`EM`)** benchmark holds a constant `SPY` weight equal to the strategy's average exposure in that segment, with the remainder in 0% cash (daily rebalanced). Low beta and lower drawdown relative to 100% buy-and-hold mostly reflect lower average market exposure.

| Segment | Factor5 (%) | Exp-Matched (%) | B&H (%) | Sharpe | EM Sharpe | B&H Sharpe | Sortino | Max DD (%) | EM DD (%) | B&H DD (%) | Win (%) | Trades | Avg Exp (%) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Dev (2020-01-01 -> 2024-12-31) | 12.44 | 25.92 | 95.23 | 0.452 | 0.741 | 0.741 | 0.616 | -11.56 | -11.42 | -33.72 | 52.17 | 23 | 31.06 |
| Holdout (2025-01-01 -> 2026-12-24, seen) | 5.81 | 8.66 | 28.37 | 0.639 | 0.826 | 0.826 | 0.887 | -3.71 | -5.86 | -18.76 | 71.43 | 7 | 29.63 |
| Full (2020-01-01 -> 2026-12-24) | 18.56 | 36.70 | 152.24 | 0.488 | 0.759 | 0.759 | 0.667 | -11.56 | -11.28 | -33.72 | 54.84 | 31 | 30.64 |

- **Market beta vs `SPY` (full):** `0.118` | **Ann. vol:** `5.30%` vs `20.14%` B&H
- **Monthly upside / downside capture vs B&H:** `20.4%` / `23.1%`
- **Ulcer index:** `4.53` | **Max DD duration:** `664` trading days
- **Sharpe 95% block-bootstrap CI (2,000×, 20d blocks):** Dev `[-0.396, 1.34]` | Holdout `[-0.433, 1.798]` (covers zero: **yes**, only `7` trades) | Full `[-0.268, 1.174]` (covers zero: **yes**)

![Equity and Drawdown](charts/equity_and_drawdown.png)

## 2. Five Factors & Locked Weights

| Factor | Weight | Cross-Asset | Formula |
| --- | --- | --- | --- |
| trend_regime | 0.25 | No | 0.40*tanh((SMA50/SMA200-1)/0.05) + 0.35*tanh((C/SMA200-1)/0.07) + 0.25*tanh(slope20(SMA50)/0.03) |
| pullback_rsi | 0.15 | No | clip((50 - WilderRSI(14)) / 25, -1, 1) |
| volatility_regime | 0.20 | No | clip(1 - 2 * causal_pct_rank_252(RV20), -1, 1) |
| volume_conviction | 0.15 | No | tanh(sum20(sign(ret) * C * V) / sum20(C * V) / 0.25) |
| credit_stress_spread | 0.25 | Yes | tanh(zscore126(log_roc20(HYG / IEF)) / 1.5) |

## 3. Profit Targets, Triggers & Actual Losses

- **Stop-loss trigger:** `-2.5%` (trigger only; gaps and costs push realized losses past it). Actual worst trade: **`-3.46%`** (`14` trades exceeded `-2.5%`).
- **Target risk per trade:** `1.5%` of equity (target only; conviction scaling, gaps and costs exceed it). Actual worst loss as % of pre-entry equity: **`-1.91%`** (`7` trades exceeded `-1.5%`).
- **Daily pause (`-1.5%`, blocks next session open):** `3` events | **Monthly pause (`-5.0%`):** `0` events | **Overall DD circuit breaker (`-12.0%`):** `False` | **Vol vetoes:** `37`

| Segment | Period | Target (%) | Avg Actual (%) | Hits | Hit Rate (%) |
| --- | --- | --- | --- | --- | --- |
| Dev | Daily | 0.35 | 0.01 | 154/1258 | 12.24 |
| Dev | Weekly | 1.00 | 0.05 | 25/262 | 9.54 |
| Dev | Monthly | 2.50 | 0.21 | 7/60 | 11.67 |
| Holdout | Daily | 0.35 | 0.01 | 48/497 | 9.66 |
| Holdout | Weekly | 1.00 | 0.06 | 5/104 | 4.81 |
| Holdout | Monthly | 2.50 | 0.24 | 1/24 | 4.17 |
| Full | Daily | 0.35 | 0.01 | 202/1755 | 11.51 |
| Full | Weekly | 1.00 | 0.05 | 30/365 | 8.22 |
| Full | Monthly | 2.50 | 0.21 | 8/84 | 9.52 |

### Exit-Type Forensics (Full Span)

| exit_type | count | share_pct | avg_pnl_pct | total_pnl_usd | avg_hold_days | same_day_exits |
| --- | --- | --- | --- | --- | --- | --- |
| STOP_LOSS | 14 | 45.20 | -2.72 | -23334.57 | 10.90 | 0 |
| TRAILING_STOP | 10 | 32.30 | 5.11 | 29989.29 | 84.10 | 0 |
| SIGNAL | 7 | 22.60 | 2.86 | 11902.00 | 52.40 | 0 |

## 4. Profit by Year & Month

| year | strategy_return_pct | benchmark_return_pct | excess_return_pct | max_drawdown_pct | end_equity |
| --- | --- | --- | --- | --- | --- |
| 2020 | 1.30 | 17.62 | -16.32 | -6.21 | 101300.93 |
| 2021 | 9.70 | 28.73 | -19.03 | -4.04 | 111130.25 |
| 2022 | -4.27 | -18.18 | 13.91 | -6.54 | 106385.05 |
| 2023 | -0.78 | 26.18 | -26.96 | -11.56 | 105554.84 |
| 2024 | 6.52 | 24.89 | -18.37 | -8.08 | 112438.37 |
| 2025 | 2.63 | 17.72 | -15.09 | -4.52 | 115391.94 |
| 2026 | 2.74 | 9.76 | -7.01 | -2.49 | 118556.75 |

| Year | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2020 | 0.07 | 0.44 | 0.00 | 0.00 | 0.00 | 0.00 | -0.76 | 3.68 | -2.40 | -1.91 | 0.27 | 2.04 |
| 2021 | -0.48 | 1.01 | 2.72 | 3.23 | -1.53 | 1.02 | 1.42 | 1.75 | -3.18 | 4.50 | -0.53 | -0.38 |
| 2022 | -4.27 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| 2023 | -0.90 | -1.51 | -2.14 | 0.79 | 0.28 | 3.95 | 2.04 | -0.90 | -2.95 | 0.81 | 0.00 | -0.06 |
| 2024 | 0.83 | 2.74 | 1.65 | -2.55 | 1.49 | 1.80 | 0.04 | 0.00 | 0.36 | -0.46 | 3.04 | -2.45 |
| 2025 | -0.70 | -0.96 | 0.00 | 0.00 | 0.00 | -0.00 | 1.18 | 1.06 | 1.86 | 1.26 | -1.10 | 0.04 |
| 2026 | 0.81 | -0.99 | 0.00 | 0.45 | 2.72 | -1.26 | 0.52 | 1.45 | -0.18 | -0.50 | -0.26 | 0.00 |

![Monthly Returns Heatmap](charts/monthly_returns_heatmap.png)

### Performance by Market Regime (Full Span)

| regime | days | share_pct | strategy_ann_ret_pct | benchmark_ann_ret_pct | strategy_sharpe | benchmark_sharpe | avg_exposure_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Bull (Calm) | 1109 | 63.20 | 4.21 | 21.14 | 0.689 | 1.703 | 44.10 |
| Bull (Volatile) | 294 | 16.80 | 1.22 | 44.83 | 0.241 | 2.346 | 16.30 |
| Bear / Grind (Low-Med Vol) | 87 | 5.00 | -5.69 | -4.46 | -2.722 | -0.236 | 0.60 |
| Bear / Crisis (High Vol) | 265 | 15.10 | 0.00 | -35.58 | 0.000 | -0.916 | 0.00 |

## 5. Ablation Studies (Breaker-Off vs Locked Rules)

Use the **breaker-off table** to compare factor value without permanent-halt confounding (`max_overall_drawdown_pct` disabled). The locked-rules table below it marks runs that halted permanently.

### 5a. Factor Ablation — Breaker Off

| variant | label | dev_return_pct | dev_sharpe | dev_max_dd_pct | dev_win_rate_pct | dev_trades | dev_halted | holdout_return_pct | holdout_sharpe | holdout_max_dd_pct | holdout_win_rate_pct | holdout_trades | holdout_halted | dev_sharpe_delta | holdout_sharpe_delta |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ALL_5_LOCKED | Full 5-Factor (Locked Weights) | 12.44 | 0.452 | -11.56 | 52.20 | 23 | No | 5.81 | 0.639 | -3.71 | 71.40 | 7 | No | 0.000 | 0.000 |
| EQUAL_WEIGHT_5 | Full 5-Factor (Equal 20% Each) | 19.97 | 0.703 | -6.76 | 61.90 | 21 | No | 8.64 | 0.985 | -3.76 | 80.00 | 5 | No | 0.251 | 0.346 |
| DROP_trend_regime | Leave-Out: trend_regime | 3.38 | 0.168 | -12.05 | 48.00 | 25 | No | 6.74 | 0.852 | -4.13 | 75.00 | 8 | No | -0.284 | 0.213 |
| DROP_pullback_rsi | Leave-Out: pullback_rsi | 12.59 | 0.420 | -13.08 | 44.40 | 27 | No | 4.44 | 0.465 | -4.52 | 55.60 | 9 | No | -0.032 | -0.174 |
| DROP_volatility_regime | Leave-Out: volatility_regime | 10.80 | 0.353 | -13.37 | 42.90 | 28 | No | 20.13 | 1.591 | -3.88 | 77.80 | 9 | No | -0.099 | 0.952 |
| DROP_volume_conviction | Leave-Out: volume_conviction | 26.44 | 0.850 | -8.28 | 59.10 | 22 | No | 7.32 | 0.784 | -3.74 | 71.40 | 7 | No | 0.398 | 0.145 |
| DROP_credit_stress_spread | Leave-Out: credit_stress_spread | 31.87 | 0.935 | -7.10 | 63.20 | 19 | No | 2.12 | 0.220 | -4.02 | 44.40 | 9 | No | 0.483 | -0.419 |
| ONLY_trend_regime | Standalone: trend_regime | 43.31 | 0.944 | -11.47 | 44.40 | 27 | No | -0.78 | -0.017 | -6.52 | 36.40 | 11 | No | 0.492 | -0.656 |
| ONLY_pullback_rsi | Standalone: pullback_rsi | 26.02 | 0.647 | -10.40 | 57.40 | 54 | No | -6.96 | -0.534 | -12.03 | 46.40 | 28 | No | 0.195 | -1.173 |
| ONLY_volatility_regime | Standalone: volatility_regime | 26.65 | 0.833 | -9.04 | 57.10 | 21 | No | 3.61 | 0.418 | -3.43 | 50.00 | 8 | No | 0.381 | -0.221 |
| ONLY_volume_conviction | Standalone: volume_conviction | 17.03 | 0.514 | -13.25 | 41.50 | 41 | No | 10.84 | 1.012 | -3.86 | 70.00 | 10 | No | 0.062 | 0.373 |
| ONLY_credit_stress_spread | Standalone: credit_stress_spread | 16.76 | 0.466 | -11.23 | 47.10 | 51 | No | 10.50 | 0.923 | -5.53 | 50.00 | 16 | No | 0.014 | 0.284 |

### 5b. Factor Ablation — Locked Rules (Halts Marked)

| variant | label | dev_return_pct | dev_sharpe | dev_max_dd_pct | dev_win_rate_pct | dev_trades | dev_halted | holdout_return_pct | holdout_sharpe | holdout_max_dd_pct | holdout_win_rate_pct | holdout_trades | holdout_halted | dev_sharpe_delta | holdout_sharpe_delta |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ALL_5_LOCKED | Full 5-Factor (Locked Weights) | 12.44 | 0.452 | -11.56 | 52.20 | 23 | No | 5.81 | 0.639 | -3.71 | 71.40 | 7 | No | 0.000 | 0.000 |
| EQUAL_WEIGHT_5 | Full 5-Factor (Equal 20% Each) | 19.97 | 0.703 | -6.76 | 61.90 | 21 | No | 8.64 | 0.985 | -3.76 | 80.00 | 5 | No | 0.251 | 0.346 |
| DROP_trend_regime | Leave-Out: trend_regime | -5.74 | -0.310 | -12.05 | 31.20 | 16 | Yes | 6.74 | 0.852 | -4.13 | 75.00 | 8 | No | -0.762 | 0.213 |
| DROP_pullback_rsi | Leave-Out: pullback_rsi | -1.98 | -0.055 | -12.22 | 31.60 | 19 | Yes | 4.44 | 0.465 | -4.52 | 55.60 | 9 | No | -0.507 | -0.174 |
| DROP_volatility_regime | Leave-Out: volatility_regime | -1.78 | -0.050 | -12.29 | 22.20 | 18 | Yes | 20.13 | 1.591 | -3.88 | 77.80 | 9 | No | -0.502 | 0.952 |
| DROP_volume_conviction | Leave-Out: volume_conviction | 26.44 | 0.850 | -8.28 | 59.10 | 22 | No | 7.32 | 0.784 | -3.74 | 71.40 | 7 | No | 0.398 | 0.145 |
| DROP_credit_stress_spread | Leave-Out: credit_stress_spread | 31.87 | 0.935 | -7.10 | 63.20 | 19 | No | 2.12 | 0.220 | -4.02 | 44.40 | 9 | No | 0.483 | -0.419 |
| ONLY_trend_regime | Standalone: trend_regime | 43.31 | 0.944 | -11.47 | 44.40 | 27 | No | -0.78 | -0.017 | -6.52 | 36.40 | 11 | No | 0.492 | -0.656 |
| ONLY_pullback_rsi | Standalone: pullback_rsi | 26.02 | 0.647 | -10.40 | 57.40 | 54 | No | -10.60 | -0.894 | -12.03 | 42.90 | 28 | Yes | 0.195 | -1.533 |
| ONLY_volatility_regime | Standalone: volatility_regime | 26.65 | 0.833 | -9.04 | 57.10 | 21 | No | 3.61 | 0.418 | -3.43 | 50.00 | 8 | No | 0.381 | -0.221 |
| ONLY_volume_conviction | Standalone: volume_conviction | 2.56 | 0.122 | -12.02 | 32.10 | 28 | Yes | 10.84 | 1.012 | -3.86 | 70.00 | 10 | No | -0.330 | 0.373 |
| ONLY_credit_stress_spread | Standalone: credit_stress_spread | 16.76 | 0.466 | -11.23 | 47.10 | 51 | No | 10.50 | 0.923 | -5.53 | 50.00 | 16 | No | 0.014 | 0.284 |

![Factor Ablation](charts/factor_ablation.png)

![Factor Correlation](charts/factor_correlation.png)

### Multi-Horizon Forward Rank IC (Dev Diagnostic Only)

| factor | ic_5d | ic_20d | p_val_20d | q_icir_20d | samples | ic_60d | ic_120d |
| --- | --- | --- | --- | --- | --- | --- | --- |
| trend_regime | -0.084 | -0.142 | 0.00 | -1.819 | 1258 | -0.028 | 0.048 |
| pullback_rsi | 0.097 | 0.195 | 0.00 | 2.348 | 1258 | 0.177 | 0.083 |
| volatility_regime | -0.023 | -0.091 | 0.00 | -1.015 | 1258 | -0.007 | 0.072 |
| volume_conviction | -0.073 | -0.172 | 0.00 | -1.367 | 1258 | -0.119 | -0.063 |
| credit_stress_spread | -0.067 | -0.059 | 0.04 | -0.156 | 1258 | -0.087 | -0.129 |

## 6. External CBOE `^VIX` Cross-Check

- **Correlation (`^VIX` vs `volatility_regime`):** `-0.487` | **`^VIX` vs 20D realized vol:** `0.803`
- **Avg `^VIX` when vetoed vs otherwise:** `22.58` vs `20.65` (`150` days with `VIX >= 30`)

![VIX and Vol Regime](charts/vix_and_vol_regime.png)

## 7. Dev Parameter Sensitivity & Monte Carlo Resampling

- **Dev-only grid (`entry_threshold × stop_loss_pct`):** `25` cells spanning Sharpe **`-0.155` to `0.779`**, with **`5` negative cells**. Performance is sensitive to both entry threshold and stop width rather than uniform across the grid.
- **Monte Carlo trade-order reshuffle (2,000×):** Reshuffled Max DD median `-6.31%`, 5th pct (worst sequence) `-10.03%`, 95th pct `-4.28%` (terminal equity is invariant to trade order under multiplicative compounding).

![Dev Sensitivity and Exits](charts/dev_sensitivity_and_exits.png)

![Rolling Sharpe](charts/rolling_sharpe.png)

![Regime and Monte Carlo](charts/regime_and_montecarlo.png)

## 8. One-Change-at-a-Time Risk-Layer Ablation (Fixed 60% Position Size)

Position size is held fixed at `60%` across every row so changing stop width does not confound exposure.

| configuration | return_pct | sharpe | max_dd_pct | ann_vol_pct | win_rate_pct | trades | halted |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Fixed 60% · All controls on | 20.73 | 0.517 | -11.89 | 5.53 | 54.80 | 31 | No |
| Remove volatility veto only | 20.22 | 0.503 | -11.90 | 5.57 | 54.50 | 33 | No |
| Remove hard stop only | 41.79 | 0.863 | -9.88 | 6.02 | 85.00 | 20 | No |
| Remove trailing stop only | 44.71 | 0.889 | -11.75 | 6.19 | 55.60 | 18 | No |
| Remove daily/monthly pauses only | 22.52 | 0.547 | -11.88 | 5.63 | 56.20 | 32 | No |
| Remove circuit breaker only | 20.73 | 0.517 | -11.89 | 5.53 | 54.80 | 31 | No |
| All controls off (signals only, 60%) | 54.17 | 1.008 | -9.60 | 6.37 | 83.30 | 12 | No |

## 9. Stress Tests (Dev Window)

| scenario | description | total_return_pct | sharpe | max_dd_pct | win_rate_pct | circuit_breaker | trades |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline (Dev 2020-2024) | Unshocked historical SPY + HYG/IEF data | 12.44 | 0.452 | -11.56 | 52.20 | No | 23 |
| Volatility Shock (2.2x, 40d) | Sudden 2.2x dispersion spike for 40 sessions | -1.99 | -0.074 | -12.02 | 35.70 | Yes | 14 |
| Equity Crash (-25%, 15d) | Acute multiplicative crash over 3 trading weeks | 9.81 | 0.379 | -11.42 | 52.40 | No | 21 |
| Overnight Gap-Down (-10%) | Tests conservative Open-gap stop-loss fill | 10.20 | 0.359 | -11.09 | 52.40 | No | 21 |
| Credit Freeze (HYG -15%, 15d) | Bond market distress testing bonus credit factor | 14.95 | 0.537 | -8.51 | 57.10 | No | 21 |
| Stagflation Grind (6 months) | -0.08%/day slow bleed across 126 sessions | 11.56 | 0.432 | -10.00 | 54.50 | No | 22 |

## 10. Transaction Cost Sensitivity (Full Span)

| cost_multiplier | commission_pct_side | slippage_bps_side | round_trip_bps | total_return_pct | sharpe | max_dd_pct | commissions_usd | trades |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0x | 0.00 | 0.00 | 0.00 | 18.73 | 0.494 | -11.08 | 0.00 | 31 |
| 0.5x | 0.03 | 1.50 | 8.00 | 17.21 | 0.458 | -11.32 | 942.66 | 31 |
| 1x | 0.05 | 3.00 | 16.00 | 18.56 | 0.488 | -11.56 | 1893.38 | 31 |
| 2x | 0.10 | 6.00 | 32.00 | -0.34 | 0.007 | -12.03 | 1912.77 | 16 |
| 4x | 0.20 | 12.00 | 64.00 | -2.21 | -0.064 | -12.06 | 3529.56 | 15 |

## 11. Untuned Cross-Instrument Check (Same Locked SPY Weights)

| symbol | role | return_pct | bh_return_pct | sharpe | bh_sharpe | max_dd_pct | bh_max_dd_pct | win_rate_pct | trades |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SPY | Primary | 18.56 | 152.24 | 0.488 | 0.759 | -11.56 | -33.72 | 54.80 | 31 |
| QQQ | Untuned Check | 48.90 | 230.53 | 0.823 | 0.804 | -9.12 | -35.12 | 46.70 | 45 |
| IWM | Untuned Check | 7.78 | 75.14 | 0.294 | 0.446 | -12.00 | -41.07 | 33.30 | 15 |

## 12. Optional Idle-Cash Reference (Not Used in Core 0% Baseline)

- Avg idle cash: `69.4%` | Core 0% return: `+18.56%` | Hypothetical flat `4.0%` sweep: `+43.29%` (Sharpe `1.002`; actual T-bill rates varied widely from ~0% in 2020–2021 to ~5% in 2023–2024, so this flat rate is illustrative only).

![Composite Score and Trades](charts/composite_score_and_trades.png)