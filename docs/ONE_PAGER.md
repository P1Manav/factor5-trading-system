# Factor5 Trading Decision System (`SPY`)

**Dumroo Hackathon 2026 · Problem 1 (Finance)** · US Equities (`SPY`, NYSE Arca) · Total-return daily OHLCV scaled by `Adj Close / Close` (`2019–2026`, warmup `2019`, Dev `2020–2024`, Holdout `2025–2026`, already seen and not retuned after viewing).

## Design

Five causal factors at bar `t` close (each in `[-1, +1]`) combine into a weighted score; orders fill at bar `t+1` open with `0.05%` commission + `3 bps` slippage per side (`16 bps` round-trip). Weights were locked before holdout inspection:

- **Trend regime (0.25):** `SMA50/200` spread, price vs `SMA200`, and `SMA50` slope.
- **Pullback timing (0.15):** contrarian Wilder `RSI(14)`, `clip((50 - RSI) / 25, -1, 1)`.
- **Volatility regime (0.20):** trailing 252-day percentile rank of 20-day realized vol (blocks entries `< -0.70`).
- **Volume conviction (0.15):** 20-day signed dollar-volume imbalance.
- **Credit risk appetite `HYG/IEF` (0.25, bonus):** 126-day z-score of 20-day `log(HYG/IEF)` change, sourced from bond ETFs to capture risk-off shifts outside equity prices.

Rules: buy flat at `score >= +0.18`; sell long at `score <= -0.10`. Position size targets `1.5%` equity risk to a `-2.5%` stop trigger (conviction-scaled, capped at `95%`). Other controls: trailing stop (`+6%` activation, `-3.5%` trail), `-1.5%` daily pause (blocks next-session open), `-5%` monthly pause, and `-12%` permanent drawdown breaker. Profit targets (`+0.35%` daily, `+1.0%` weekly, `+2.5%` monthly) are tracked without forcing trades.

## Results (vs Exposure-Matched and Buy & Hold)

| Segment | Factor5 | EM | SPY B&H | Sharpe (F5 / EM / B&H) | Max DD (F5 / EM / B&H) | Win | Trades |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dev (2020–2024) | +12.44% | +25.92% | +95.23% | 0.452 / 0.741 / 0.741 | -11.56% / -11.42% / -33.72% | 52.2% | 23 |
| Holdout (2025–2026) | +5.81% | +8.66% | +28.37% | 0.639 / 0.826 / 0.826 | -3.71% / -5.86% / -18.76% | 71.4% | 7 |
| Full (2020–2026) | +18.56% | +36.70% | +152.24% | 0.488 / 0.759 / 0.759 | -11.56% / -11.28% / -33.72% | 54.8% | 31 |

Factor5 trails both `SPY` buy-and-hold and the constant average-exposure (`EM`, `30.6%` full) benchmark in every segment; lower beta (`0.118`) and lower drawdown vs 100% B&H mostly reflect low exposure. Holdout has only `7` trades, and its Sharpe 95% CI is `[-0.433, 1.798]` (covers zero). Full CI is `[-0.268, 1.174]` (covers zero). Full targets were hit `11.5%` daily, `8.2%` weekly, and `9.5%` monthly. With the breaker off, factor results are mixed: dropping `credit_stress_spread` *improved* Dev Sharpe (`0.452 → 0.935`) but *lowered* Holdout (`0.639 → 0.220`); dropping `volatility_regime` *lowered* Dev (`0.353`) but *raised* Holdout (`1.591`); dropping `volume_conviction` improved both (`0.850`, `0.784`). Holding size fixed at `60%`, removing the `-2.5%` hard stop raised return (`+20.73% → +41.79%`) and lowered DD (`-11.89% → -9.88%`), consistent with whipsaw on this sample.

## Limits and What Was Left Out

Left out shorting, leverage, options, intraday bars, ML models, and post-holdout retuning to stay interpretable and auditable. Limits: `HYG/IEF` mixes credit and interest-rate risk; `-2.5%` stop and `1.5%` risk are triggers/targets (actual worst trade `-3.46%`, worst equity loss `-1.91%`, `14` trades worse than `-2.5%`); non-gap stops assume fills at the stop minus slippage; Dev sensitivity grid spans Sharpe `-0.155` to `0.779` (`5/25` negative cells); `2x` costs (`32 bps`) hit the `-12%` breaker (`-0.34%`); Dev 20D rank IC is negative for trend (`-0.142`), vol (`-0.091`), volume (`-0.172`), and credit (`-0.059`), positive for RSI (`+0.195`). Details: `reports/BACKTEST_REPORT.md`.

## AI Log

- **Used AI for:** code scaffolding, factor/engine implementation, charts, HTML dashboard, tests, and demo recording script.
- **What it got wrong:** delayed the daily loss pause by one day; ignored `Adj Close` dividends (distorting `SPY`, `HYG`, and `IEF`); used sample std of negatives instead of true downside deviation for Sortino; dropped the first week/month in target counts; snapped future `explain` dates to the last bar; defaulted `fetch_data.py` to 2 files; passed `--no-build-isolation --no-deps` (breaking fresh venvs); confounded ablations with the 12% breaker and variable stop-based sizing; overstated a sensitivity grid with 5 negative cells as a "broad green plateau"; omitted an exposure-matched benchmark.
- **Changed or rejected:** fixed each bug with regression tests, added exposure-matched, breaker-off, and fixed-60% risk-layer checks, rewrote overstated claims, kept locked weights instead of tuning on the seen holdout, and rejected legacy PyTorch/DL complexity.
