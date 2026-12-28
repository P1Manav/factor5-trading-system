# Factor5 Trading Decision System (`SPY`)

**Dumroo Hackathon 2026 · Problem 1 (Finance)** · `SPY` (NYSE Arca), dividend-adjusted daily OHLCV (`2019–2026`; warmup `2019`, Dev `2020–2024`, Holdout `2025–2026`, already seen and not retuned).

## Design

Five causal factors at bar `t` close (`[-1, +1]`) combine into a weighted score; orders fill at bar `t+1` open (`0.05%` commission + `3 bps` slippage per side, `16 bps` round-trip). Weights were locked before holdout inspection:

- **Trend (0.25):** `SMA50/200` spread, price vs `SMA200`, `SMA50` slope.
- **Pullback RSI (0.15):** `clip((50 - WilderRSI(14)) / 25, -1, 1)`.
- **Volatility (0.20):** 252D causal rank of 20D realized vol (veto `< -0.70`).
- **Volume (0.15):** 20D signed dollar-volume imbalance.
- **Credit `HYG/IEF` (0.25, bonus):** 126D z-score of 20D `log(HYG/IEF)` change, sourced from bond ETFs to capture non-equity risk-off shifts.

Rules: buy flat at `score >= +0.18`; sell long at `score <= -0.10`. Sizing targets `1.5%` equity risk to a `-2.5%` stop trigger (conviction-scaled, max `95%`). Controls: trailing stop (`+6%` trigger, `-3.5%` trail), `-1.5%` daily pause (next-session open), `-5%` monthly pause, `-12%` permanent drawdown breaker. Targets (`+0.35%` daily, `+1.0%` weekly, `+2.5%` monthly) are tracked without forcing trades.

## Results (Total Return, vs Exposure-Matched and Buy & Hold)

| Segment | Factor5 | EM | SPY B&H | Sharpe (F5/EM/B&H) | Max DD (F5/EM/B&H) | Win | Trades |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dev (2020–2024) | +12.44% | +25.92% | +95.23% | 0.452 / 0.741 / 0.741 | -11.56% / -11.42% / -33.72% | 52.2% | 23 |
| Holdout (2025–2026) | +5.81% | +8.66% | +28.37% | 0.639 / 0.826 / 0.826 | -3.71% / -5.86% / -18.76% | 71.4% | 7 |
| Full (2020–2026) | +18.56% | +36.70% | +152.24% | 0.488 / 0.759 / 0.759 | -11.56% / -11.28% / -33.72% | 54.8% | 31 |

Factor5 trails both `SPY` B&H and the constant average-exposure (`EM`, `30.6%` full) benchmark in every segment; low beta (`0.118`) and lower DD vs 100% B&H mostly reflect low exposure. Holdout has `7` trades; Sharpe 95% CI is `[-0.433, 1.798]` (full `[-0.268, 1.174]`), both covering zero. Full targets hit `11.5%` daily, `8.2%` weekly, `9.5%` monthly. Breaker-off ablation is mixed: dropping credit *raised* Dev Sharpe (`0.935`) but *cut* Holdout (`0.220`); dropping vol *cut* Dev (`0.353`) but *raised* Holdout (`1.591`); dropping volume raised both (`0.850`, `0.784`). Fixed-`60%` risk ablation: removing the `-2.5%` stop raised return (`+20.73% → +41.79%`) and lowered DD (`-11.89% → -9.88%`), consistent with whipsaw on this sample.

## Limits and What Was Left Out

Left out shorting, leverage, options, intraday bars, ML, and post-holdout tuning for clarity. Limits: `HYG/IEF` mixes credit and rate risk; `-2.5%` stop and `1.5%` risk are triggers/targets (worst trade `-3.46%`, worst equity loss `-1.91%`, `14` trades worse than `-2.5%`); non-gap stops assume fills minus slippage; Dev grid spans Sharpe `-0.155` to `0.779` (`5/25` negative); `2x` costs hit the breaker (`-0.34%`); Dev 20D IC is negative for trend (`-0.142`), vol (`-0.091`), volume (`-0.172`), credit (`-0.059`), positive for RSI (`+0.195`). Full tables: `reports/BACKTEST_REPORT.md`.

## AI Log

- **Used for:** code scaffolding, engine, charts, dashboard, tests, and demo script.
- **Got wrong:** 1-day late daily pause; missing `Adj Close` dividends; wrong Sortino downside std; dropped first week/month targets; future `explain` date fallback; `fetch_data.py` default 2 files; `--no-build-isolation --no-deps` venv failure; breaker/sizing-confounded ablations; "broad green plateau" claim (5 negative cells); missing EM benchmark.
- **Changed/rejected:** fixed all bugs with regression tests, added EM, breaker-off, and fixed-60% checks, rewrote claims, refused holdout retuning, and dropped PyTorch/DL complexity.
