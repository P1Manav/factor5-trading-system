# Factor5 Trading Decision System (`SPY`)

A causal 5-factor trading decision system on `SPY` (US Equities, NYSE Arca) using dividend-adjusted daily OHLCV data (`2019–2026`), a cross-asset bond ratio (`HYG/IEF`), next-open fills (`16 bps` round-trip cost), risk controls, and offline reporting. Built for Dumroo Hackathon 2026, Problem 1 (Finance). Historical simulation only; no real money.

## Setup

Python 3.10+ (install, tests, and full run verified in a fresh Windows Python 3.12 venv; macOS/Linux activate syntax below is standard and was not executed on this Windows machine):

```bash
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1   |   macOS/Linux: source .venv/bin/activate
python -m pip install -e ".[dev]"
```

## Run and Test

```bash
python -m factor5 run                                      # backtest, ablations, charts, report, dashboard
python -m factor5 demo                                     # guided terminal summary
python -m factor5 explain --date 2020-02-24 --in-position  # factor waterfall for any date in range
python -m factor5 signal                                   # latest bar signal and risk plan
python -m pytest -v                                        # 17 unit, causality, and accounting tests
```

Optional data refresh (defaults to all six bundled files: `SPY`, `HYG`, `IEF`, `^VIX`, `QQQ`, `IWM`):

```bash
python scripts/fetch_data.py
```

## Headline Results (Total Return, Net of 16 bps Round-Trip Costs)

Exposure-matched (`EM`) holds a constant `SPY` weight equal to Factor5's average exposure in each segment, with the rest in 0% cash (daily rebalanced). The `2025–2026` holdout has already been seen during prior checks and was not retuned after viewing.

| Segment | Factor5 | EM | SPY B&H | Sharpe (F5 / EM / B&H) | Max DD (F5 / EM / B&H) | Win Rate | Trades | Avg Exp |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Dev (2020–2024) | +12.44% | +25.92% | +95.23% | 0.452 / 0.741 / 0.741 | -11.56% / -11.42% / -33.72% | 52.2% | 23 | 31.1% |
| Holdout (2025–2026, seen) | +5.81% | +8.66% | +28.37% | 0.639 / 0.826 / 0.826 | -3.71% / -5.86% / -18.76% | 71.4% | 7 | 29.6% |
| Full (2020–2026) | +18.56% | +36.70% | +152.24% | 0.488 / 0.759 / 0.759 | -11.56% / -11.28% / -33.72% | 54.8% | 31 | 30.6% |

- **Benchmark comparison:** Factor5 loses to both `SPY` buy-and-hold and the exposure-matched benchmark in Dev, Holdout, and Full. Low beta (`0.118`) and lower drawdown vs 100% B&H mostly reflect low average exposure (`30.6%`).
- **Uncertainty:** Holdout has only `7` trades; Sharpe 95% block-bootstrap CI is `[-0.433, 1.798]` (covers zero). Full CI is `[-0.268, 1.174]` (covers zero).
- **Triggers vs realized losses:** Stop trigger is `-2.5%` and target risk is `1.5%` of equity, but gaps, costs, and conviction scaling exceed them (worst trade `-3.46%`; worst equity loss `-1.91%`).

## Limits

- `HYG/IEF` mixes corporate credit risk with Treasury interest-rate/duration risk.
- Single-ETF daily bars (long-only, cash-secured, no shorting/options); non-gap stop fills are assumed at the stop price minus slippage.
- Dev parameter grid spans Sharpe `-0.155` to `0.779` with `5/25` negative cells; results depend on entry threshold and stop width.
- At `2x` costs (`32 bps` round-trip), the locked strategy hits the `-12%` circuit breaker (`-0.34%`).
- Idle cash earns `0%` in core results.

## Key Files

- [docs/ONE_PAGER.md](docs/ONE_PAGER.md) and [docs/ONE_PAGER.pdf](docs/ONE_PAGER.pdf) — one-page design, limits, and AI log
- [docs/LIVE_CALL_PREP.md](docs/LIVE_CALL_PREP.md) — decision flow, rule locations, and five likely live edits
- [reports/BACKTEST_REPORT.md](reports/BACKTEST_REPORT.md) — full tables, ablations, targets by segment, monthly returns
- [reports/dashboard.html](reports/dashboard.html) — offline interactive report (dark/light themes, keyboard shortcuts `1–5`, `T`, `/`)
- [demo/factor5_walkthrough.mp4](demo/factor5_walkthrough.mp4) — captioned 1080p walkthrough video
