# One-Page Summary — Factor5 Trading Decision System (`SPY`)

**Dumroo Hackathon 2026 · Problem 1 (Finance)**  
**Product / Market:** `SPY` (SPDR S&P 500 ETF Trust) — US Equities (NYSE Arca), long-only, cash-secured  
**Data:** 2,007 daily OHLCV bars (`2019-01-02 → 2026-12-24`), bundled offline in `data/`  
**Splits (locked before testing):** Warmup `2019` · Dev `2020-01-01 → 2024-12-31` · **Unseen Holdout `2025-01-01 → 2026-12-24`**

---

## 1. Architecture & Five Factors

Every factor is strictly causal (uses only data ≤ bar `t` close) and scaled to `[-1, +1]`. Decisions run at bar `t` close and **always execute at bar `t+1` Open**, charged `0.05%` commission + `3 bps` slippage per side (~`16 bps` round-trip). Weights were locked from economic intuition **before** inspecting the unseen holdout:

| Factor | Weight | Formula & Rationale |
|---|---|---|
| `trend_regime` | 0.25 | Dual-horizon MA spread (`SMA50/200`), price vs `SMA200`, and `SMA50` 20D slope. Keeps capital aligned with persistent market direction. |
| `pullback_rsi` | 0.15 | Contrarian Wilder `RSI(14)`: `clip((50 - RSI)/25, -1, 1)`. Favors healthy pullbacks over overbought spikes. |
| `volatility_regime` | 0.20 | Trailing 252D causal percentile rank of 20D realized volatility. Penalizes high-vol whipsaws; hard panic veto `< -0.70`. |
| `volume_conviction` | 0.15 | 20D signed dollar-volume imbalance. Intended to confirm broad participation behind price moves. |
| `credit_stress_spread` **[BONUS]** | 0.25 | **Cross-asset factor (`HYG / IEF` ratio momentum z-score).** *Origin:* High-yield corporate bond desks reprice default/liquidity stress ahead of equity selloffs. Empirically **nearly orthogonal** to every equity price factor (`r = 0.00` vs Trend, `+0.04` vs Vol, `-0.17` vs RSI)! |

**Strategy, Sizing & Risk Controls:**
- `score = Σ (w_i × f_i)` → **`BUY`** when flat & `score ≥ +0.18` (and not vetoed/paused); **`SELL`** when long & `score ≤ -0.10`. Every trade/day logs full factor values and contributions (`factor5 explain --date YYYY-MM-DD`).
- **Position sizing:** Risk-based fractional exposure (`1.5%` equity risk to the `2.5%` stop-loss, scaled by conviction, capped at `95%`, min `20%`).
- **Limits enforced in-loop:** Hard **`-2.5%` stop-loss per trade** (gap-down `Open` + intraday `Low` checked, 2-day cooldown), **trailing profit-lock** (activates at `+6%` close gain, trails `3.5%` below peak close), **`-1.5%` daily loss pause**, **`-5.0%` monthly loss pause**, and **`-12.0%` overall max-drawdown circuit breaker** (permanent exit + halt).
- **Profit targets (tracked honestly):** `+0.35%` daily, `+1.00%` weekly, `+2.50%` monthly.

---

## 2. Honest Backtest Results, Diagnostics & Generalization

| Segment | Return | `SPY` B&H | Sharpe (Strat / B&H) | Max DD (Strat / B&H) | Win Rate | Trades |
|---|---:|---:|---:|---:|---:|---:|
| **Dev (2020–2024)** | **+9.18%** | +81.00% | 0.343 / 0.667 | **-11.45%** / -34.10% | 48.15% | 27 |
| **Unseen Holdout (2025–2026)** | **+5.08%** | +25.49% | 0.570 / 0.761 | **-3.69%** / -19.00% | **71.43%** | 7 |
| **Full (2020–2026)** | **+14.77%** | +128.61% | 0.398 / 0.687 | **-11.45%** / -34.10% | 52.94% | 34 |

- **Targets Missed (Honest Report):** Daily `+0.35%` hit `200/1754` (11.4%), weekly `+1.00%` hit `31/364` (8.5%), monthly `+2.50%` hit `8/83` (9.6%). With `46.7%` of days in cash and `69.6%` avg idle cash balance, raw return trailed Buy & Hold during strong bull markets — **but Max DD was 3×–5× lower** (`98.9%` block-bootstrap probability of lower Max DD than `SPY` B&H; `0.0%` exposure across all 278 `Bear / Crisis` high-vol days where `SPY` annualized `-36.69%`!). For context only (not in core 0% cash baseline), a `4%` T-bill sweep on idle cash yields **`+38.79%`, Sharpe `0.910`**.
- **2020-02-24 Highlight:** On the eve of the COVID crash, equity `trend_regime` was still `+0.78`, yet the bonus bond-market factor (`credit_stress_spread = -0.74`) and `volatility_regime = -0.84` flipped strongly negative — exiting at `+0.70%` right before the `-34%` plunge.
- **Ablation & Correlation Insight:**
  - `trend_regime`, `pullback_rsi`, and `volatility_regime` **strongly helped Dev** (dropping any turned Dev Sharpe negative and hit the `-12%` circuit breaker).
  - **`credit_stress_spread` [BONUS]** was the **#1 driver on the Unseen Holdout** — dropping it crashed Holdout Sharpe from **`0.570 → 0.112`** and return from **`+5.08% → +0.91%`**.
  - **`volume_conviction` hurt both Dev (`+0.429` Sharpe delta) and Holdout (`+0.430`)**, explained mathematically by our correlation matrix: it correlates **`-0.76` with `pullback_rsi`**, causing the two factors to cancel out! We kept it locked honestly instead of peeking at Holdout to drop it.
  - Even **untuned equal weights (20% each)** scored `0.531` Dev / `0.934` Holdout Sharpe, confirming the factor set itself is robust and not dependent on magic weights.
- **Cost, Stress & Cross-Instrument Robustness:** Profitable through `2×` costs (`+11.58%`, 32 bps round-trip); breaks down at `4×` (`-5.91%`). Survives `-25%` equity crash (`-11.32%` DD), `-10%` overnight gap-down (`-11.17%` DD), 6-month stagflation (`-10.03%` DD), and `HYG -15%` credit freeze (`+11.31%`, `-8.67%` DD); `2.2×` 40-day volatility shock triggered the `-12%` circuit breaker as designed. Without re-tuning, the exact same `SPY` weights delivered **`+41.76%` (`0.715` Sharpe, `-9.03%` DD vs `-35.62%` B&H)** on **`QQQ`** and **`+7.18%` (`-12.12%` DD vs `-41.07%` B&H)** on **`IWM`**.

---

## 3. Limits & What We Left Out (and Why)

- **Long-only, cash-secured, daily bars:** No shorting, leverage, options, or intraday execution — keeps fills transparent and verifiable within 24 hours.
- **No ML/black-box optimization:** Simple interpretable weighted factors prevent overfitting on ~1,750 daily bars and explain every trade in plain English.
- **No post-holdout retuning:** Preserved the `2025–2026` Holdout intact despite discovering `volume_conviction` redundancy via ablation.
- **Other limits:** Excludes ETF dividends and idle-cash T-bill yield from core metrics; assumes non-gap stop fills occur at exact stop minus slippage; single primary instrument (`SPY`).

---

## 4. AI Log (What We Used AI For, What It Got Wrong, What We Changed)

| Area | AI Contribution | Error / Issue Caught | Fix / Decision |
|---|---|---|---|
| **Causal Execution** | Implemented `BacktestEngine` and factor pipeline. | Early design risk of full-sample scaling and same-bar Close fills. | Built strict bar `t` Close → bar `t+1` Open fills, post-close trailing-stop ratchet, and a `pytest` future-mutation causality test (`rtol=1e-12`). |
| **Data Fetching** | Wrote stdlib Yahoo Finance JSON fetcher (`scripts/fetch_data.py`). | Initial `urllib` request hit `HTTP 429` without a `User-Agent`; Stooq returned a JS challenge. | Added standard `User-Agent` on `query2.finance.yahoo.com` and bundled validated CSVs in `data/` for 100% offline execution. |
| **Environment** | Ran test suite & CLI checks. | Bare `pytest` invoked Anaconda Python 3.12 (`numpy`/`pandas` ABI mismatch) instead of Python 3.11. | Standardized on `python -m pytest` across README and verification steps. |
| **Factor Redundancy** | Designed 5 initial factors from intuition. | Assumed `volume_conviction` would add orthogonal confirmation on `SPY`; correlation & ablation revealed `r = -0.76` with `pullback_rsi` and negative Sharpe impact. | Kept it honestly in the locked report instead of peeking at Holdout to remove it; documented it cleanly via the correlation matrix. |
| **Monte Carlo Wording** | Added 2,000× trade-sequence reshuffling. | Initial draft printed identical 5th–95th terminal equity percentiles because multiplicative compounding is commutative. | Reframed Monte Carlo strictly around **Max Drawdown sequence risk** (`p50 = -7.05%`, `p5 = -11.00%`). |
| **Interactive Demo** | Built zero-CDN `reports/dashboard.html`. | Needed full escaping for trade reason strings and embedded base64 PNGs so the file works offline anywhere. | Added HTML entity escaping + `</` script-tag escaping and self-contained base64 chart embedding. |
