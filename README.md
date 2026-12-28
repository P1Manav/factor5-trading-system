# Factor5 Trading Decision System (`SPY`)

![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)
![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)

A standalone, strictly causal, offline-reproducible **5-Factor Trading Decision System** for US Equities (`SPY`, NYSE Arca) featuring a **bonus cross-asset bond-market credit signal (`HYG / IEF`)**, risk-based fractional sizing, hard stop-losses, trailing profit-locks, daily/monthly loss pauses, an overall max-drawdown circuit breaker, ablation & correlation diagnostics, Monte Carlo resampling, 5 stress scenarios, untuned cross-instrument robustness checks (`QQQ`, `IWM`), and a **zero-CDN interactive HTML dashboard**.

> Built for **Dumroo Hackathon 2026 · Problem 1 (Finance)**. Historical simulation only — no real money and not financial advice.

---

## Quick Start (100% Offline with Bundled Data)

```bash
# 1. Install (minimal dependencies: numpy, pandas, matplotlib, scipy, PyYAML)
python -m pip install --no-build-isolation --no-deps -e .
python -m pip install numpy pandas matplotlib scipy PyYAML pytest

# 2. Run full backtest, ablation, stress tests, charts, report & HTML dashboard
python -m factor5 run

# 3. Guided CLI demo
python -m factor5 demo

# 4. Explain ANY historical trading day with an ASCII 5-factor waterfall
python -m factor5 explain --date 2020-02-24 --in-position

# 5. Run unit, causality, accounting, stop-loss & circuit-breaker tests
python -m pytest -v
```

### Live Parameter Overrides (No Code Edits Needed)
```bash
python -m factor5 run --symbol QQQ --out reports_qqq
python -m factor5 run --stop-loss 3.0 --entry-threshold 0.22 --cost-mult 2.0
python -m factor5 run --weights trend_regime=0.35,pullback_rsi=0.20,volatility_regime=0.20,volume_conviction=0.0,credit_stress_spread=0.25
```

---

## Headline Results (Net of 16 bps Round-Trip Costs)

| Segment | Return | `SPY` B&H | Sharpe (Strat / B&H) | Max DD (Strat / B&H) | Win Rate | Trades |
|---|---:|---:|---:|---:|---:|---:|
| **Dev (2020–2024)** | **+9.18%** | +81.00% | 0.343 / 0.667 | **-11.45%** / -34.10% | 48.15% | 27 |
| **Unseen Holdout (2025–2026)** | **+5.08%** | +25.49% | 0.570 / 0.761 | **-3.69%** / -19.00% | **71.43%** | 7 |
| **Full (2020–2026)** | **+14.77%** | +128.61% | 0.398 / 0.687 | **-11.45%** / -34.10% | 52.94% | 34 |

- **Bonus `HYG/IEF` credit factor:** Virtually orthogonal to equity factors (`r = 0.00` vs Trend, `+0.04` vs Vol); dropping it crashed Unseen Holdout Sharpe from **`0.570 → 0.112`**.
- **Tail-risk protection:** **`98.9%`** block-bootstrap probability of lower Max DD than `SPY` B&H; `0.0%` exposure during all 278 `Bear / Crisis` days (where `SPY` annualized `-36.69%`).
- **Untuned cross-instrument check (same locked weights):** **`QQQ`** `+41.76%` (`0.715` Sharpe, `-9.03%` DD vs `-35.62%` B&H); **`IWM`** `+7.18%` (`-12.12%` DD vs `-41.07%` B&H).

---

## Repository Layout

```text
├── config/strategy.yaml          # Locked pre-holdout config (splits, weights, sizing, costs, limits)
├── data/                         # Bundled offline daily OHLCV CSVs (SPY, HYG, IEF, VIX, QQQ, IWM)
├── docs/ONE_PAGER.md             # Design, bonus origin, honest findings, limits & AI log
├── reports/
│   ├── dashboard.html            # Zero-CDN interactive HTML dashboard (embedded charts + Trade Explorer)
│   ├── BACKTEST_REPORT.md        # Full Markdown report
│   ├── charts/                   # 6 publication-grade PNG charts
│   └── *.csv, summary.json       # Trades, decisions, ablation, regime, stress, IC, cost tables
├── scripts/fetch_data.py         # Optional Yahoo Finance CSV refresh script
├── src/factor5/                  # Standalone modular Python package (config, data, factors,
│                                 # decision_engine, portfolio, engine, stress, analytics,
│                                 # charts, dashboard, report, cli)
└── tests/test_factor5.py         # Pytest suite (causality, OHLCV, accounting, stops, CLI)
```

*(Optional)* Refresh CSVs from Yahoo Finance: `python scripts/fetch_data.py --symbols SPY HYG IEF ^VIX QQQ IWM --start 2019-01-01`
