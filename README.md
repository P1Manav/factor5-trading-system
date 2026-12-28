# Factor5 Trading Decision System (`SPY`)

![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)
![Tests: 13 passing](https://img.shields.io/badge/tests-13%20passing-brightgreen.svg)
![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)

A standalone, strictly causal, offline-reproducible **5-Factor Trading Decision System** for US Equities (`SPY`, NYSE Arca) featuring a **bonus cross-asset bond-market credit signal (`HYG / IEF`)**, risk-based fractional sizing, hard stop-losses, trailing profit-locks, daily/monthly loss pauses, an overall max-drawdown circuit breaker, ablation & correlation diagnostics, external `^VIX` cross-validation, Dev-only parameter plateau heatmap, exit-type forensics, Monte Carlo resampling, 5 stress scenarios, untuned cross-instrument robustness checks (`QQQ`, `IWM`), a **zero-CDN interactive HTML dashboard**, and a **1080p walkthrough video**.

> Built for **Dumroo Hackathon 2026 · Problem 1 (Finance)**. Historical simulation only — no real money and not financial advice.

---

## Quick Start (100% Offline with Bundled Data)

```bash
# 1. Install (minimal dependencies: numpy, pandas, matplotlib, scipy, PyYAML)
python -m pip install --no-build-isolation --no-deps -e .
python -m pip install numpy pandas matplotlib scipy PyYAML pytest

# 2. Run full backtest, diagnostics, 8 charts, report & interactive HTML dashboard
python -m factor5 run

# 3. Guided CLI demo
python -m factor5 demo

# 4. Explain ANY historical trading day with an ASCII 5-factor waterfall
python -m factor5 explain --date 2020-02-24 --in-position

# 5. Inspect the latest available bar signal + exact stop-loss / trail plan
python -m factor5 signal

# 6. Run all 13 unit, causality, accounting, stop-loss & CLI tests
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

- **Benchmark-relative risk:** Beta **`0.117`**, Ann. Vol **`5.34%`** vs `20.19%` B&H, Monthly Capture **`20.9%` up / `24.9%` down**, **`98.9%`** block-bootstrap probability of lower Max DD than `SPY` B&H, **`0.0%` exposure** across all 278 `Bear / Crisis` days.
- **Exit-type asymmetry:** `STOP_LOSS` avg **`-2.68%`** (`8.7d`, `n=16`) vs `SIGNAL` **`+2.68%`** (`46.4d`, `n=8`) vs `TRAILING_STOP` **`+4.83%`** (`84.1d`, `n=10`).
- **Risk-layer ablation discovery:** Same 5-factor signals at 95% fixed size with **no tight `-2.5%` stop** returned **`+84.96%`**, **Sharpe `0.948`** (vs `0.687` B&H), **Max DD `-14.07%`** (vs `-34.10%` B&H), **`83.3%` win rate** (12 trades) — proving the tight fixed stop caused whipsaw while the underlying signals + `volatility_regime` veto genuinely added alpha. Core report keeps locked `-2.5%` untouched.
- **Bonus `HYG/IEF` credit factor:** Virtually orthogonal (`r = 0.00` vs Trend, `+0.04` vs Vol); dropping it crashed Unseen Holdout Sharpe **`0.570 → 0.112`**.
- **External `^VIX` cross-check:** `r = +0.803` (20D realized vol vs `^VIX`), `r = -0.490` (`volatility_regime` vs `^VIX`).
- **Untuned cross-instrument check:** **`QQQ`** `+41.76%` (`0.715` Sharpe, `-9.03%` DD vs `-35.62%` B&H); **`IWM`** `+7.18%` (`-12.12%` DD vs `-41.07%` B&H).

---

## Key Outputs & Walkthrough Video

```text
├── config/strategy.yaml          # Locked pre-holdout config (splits, weights, sizing, costs, limits)
├── data/                         # Bundled offline daily OHLCV CSVs (SPY, HYG, IEF, VIX, QQQ, IWM)
├── demo/factor5_walkthrough.mp4  # Recorded 1080p H.264 walkthrough (intro, live dashboard, CLI, outro)
├── docs/ONE_PAGER.md             # Design, bonus origin, honest findings, limits & AI log
├── reports/
│   ├── dashboard.html            # Zero-CDN interactive HTML dashboard (dark/light, sortable trades, CSV export)
│   ├── BACKTEST_REPORT.md        # Full Markdown report (11 sections + exact penny reconciliation)
│   ├── charts/                   # 8 publication-grade PNG charts
│   └── *.csv, summary.json       # Trades, decisions, ablation, exits, VIX, Dev grid, stress, IC, costs
├── scripts/
│   ├── fetch_data.py             # Optional Yahoo Finance CSV refresh script
│   └── record_walkthrough.py     # Playwright + ffmpeg 1080p walkthrough video generator
├── src/factor5/                  # Standalone modular Python package
└── tests/test_factor5.py         # 13 pytest checks (causality, stops, accounting, VIX, CLI)
```
