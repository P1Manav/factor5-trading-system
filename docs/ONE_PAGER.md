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
| `trend_regime` | 0.25 | Dual-horizon MA spread (`SMA50/200`), price vs `SMA200`, and `SMA50` 20D slope. Keeps capital aligned with persistent direction. |
| `pullback_rsi` | 0.15 | Contrarian Wilder `RSI(14)`: `clip((50 - RSI)/25, -1, 1)`. Favors healthy pullbacks over overbought spikes. |
| `volatility_regime` | 0.20 | Trailing 252D causal percentile rank of 20D realized volatility (`r = 0.803` vs CBOE `^VIX`!). Hard panic veto `< -0.70`. |
| `volume_conviction` | 0.15 | 20D signed dollar-volume imbalance. Intended to confirm institutional participation behind price moves. |
| `credit_stress_spread` **[BONUS]** | 0.25 | **Cross-asset factor (`HYG / IEF` ratio momentum z-score).** *Origin:* High-yield corporate bond desks reprice default/liquidity stress ahead of equity selloffs. Empirically **orthogonal** to equity price factors (`r = 0.00` vs Trend, `+0.04` vs Vol, `-0.17` vs RSI)! |

**Strategy, Sizing & Risk Controls:**
- `score = Σ (w_i × f_i)` → **`BUY`** when flat & `score ≥ +0.18` (and not vetoed/paused); **`SELL`** when long & `score ≤ -0.10`. Explain any bar via `python -m factor5 explain --date YYYY-MM-DD` or latest bar via `python -m factor5 signal`.
- **Position sizing:** Risk-based fractional exposure (`1.5%` equity risk to the `2.5%` stop-loss, scaled by conviction, capped at `95%`, min `20%`). Average market exposure is `30.4%` (`57.1%` when invested).
- **Hard limits enforced in-loop:** **`-2.5%` stop-loss per trade** (gap-down `Open` + intraday `Low`, 2-day cooldown), **trailing profit-lock** (activates at `+6%` close gain, trails `3.5%` below peak close), **`-1.5%` daily loss pause**, **`-5.0%` monthly loss pause**, and **`-12.0%` overall max-drawdown circuit breaker** (permanent exit + halt).
- **Profit targets (tracked honestly):** `+0.35%` daily, `+1.00%` weekly, `+2.50%` monthly.

---

## 2. Honest Backtest Results, Forensics & Generalization

| Segment | Return | `SPY` B&H | Sharpe (Strat / B&H) | Max DD (Strat / B&H) | Win Rate | Trades |
|---|---:|---:|---:|---:|---:|---:|
| **Dev (2020–2024)** | **+9.18%** | +81.00% | 0.343 / 0.667 | **-11.45%** / -34.10% | 48.15% | 27 |
| **Unseen Holdout (2025–2026)** | **+5.08%** | +25.49% | 0.570 / 0.761 | **-3.69%** / -19.00% | **71.43%** | 7 |
| **Full (2020–2026)** | **+14.77%** | +128.61% | 0.398 / 0.687 | **-11.45%** / -34.10% | 52.94% | 34 |

- **Benchmark-Relative Risk (Full):** **Beta `0.117`** · Ann. Vol **`5.34%`** vs `20.19%` B&H (**3.8× lower**) · Monthly Capture **`20.9%` up / `24.9%` down** · **98.9%** block-bootstrap probability of lower Max DD than B&H · **`0.0%` exposure** across all 278 `Bear / Crisis` days (`SPY` ann. `-36.69%`) · Penny reconciliation diff **`-$0.01`** (exact accounting!).
- **Exit-Type Forensics (Asymmetric Payoff):** `STOP_LOSS` (`n=16`) avg **`-2.68%`**, `8.7d` · `SIGNAL` (`n=8`) avg **`+2.68%`**, `46.4d` · `TRAILING_STOP` (`n=10`) avg **`+4.83%`**, `84.1d`. Cuts losers fast; lets winners run nearly **10× longer**.
- **Risk-Layer Ablation (Why Core Lagged B&H):** Disabling the tight `-2.5%` fixed stop revealed the true power of our 5-factor + `HYG/IEF` signals — **`Unrisked Signals (95% fixed, no stops)` returned `+84.96%`, Sharpe `0.948` (vs `0.687` B&H), Max DD `-14.07%` (vs `-34.10%` B&H), `83.3%` win rate across only 12 clean regime trades!** Turning off the `volatility_regime` veto *reduced* return (`+14.77% → +13.17%`) and Sharpe (`0.398 → 0.359`), proving the veto helped. We kept the locked `-2.5%` core honestly reported instead of retuning on Holdout.
- **Targets Missed (Honest Report):** Daily `+0.35%` hit `11.4%`, weekly `+1.00%` hit `8.5%`, monthly `+2.50%` hit `9.6%`. Core assumes `0%` interest on idle cash (`69.6%` avg cash balance); as reference context only, a `4%` T-bill sweep reaches **`+38.79%`, Sharpe `0.910`**.
- **External `^VIX` Cross-Check:** Internal 20D realized vol correlates **`r = +0.803`** with real CBOE `^VIX`; our `volatility_regime` factor correlates **`r = -0.490`**, averaging `VIX = 23.7` on vetoed signals vs `20.6` otherwise.
- **Ablation, Correlation & Dev Plateau:**
  - `trend_regime`, `pullback_rsi`, and `volatility_regime` strongly helped Dev (dropping any flipped Sharpe negative and hit `-12%`).
  - **`credit_stress_spread` [BONUS]** was the **#1 Holdout driver** (dropping it crashed Holdout Sharpe **`0.570 → 0.112`**) and exited `2020-02-24` right before COVID despite `trend_regime = +0.78`.
  - **`volume_conviction` hurt both Dev (`+0.429`) and Holdout (`+0.430`)** because it correlates **`-0.76` with `pullback_rsi`**, canceling pullback entries — kept locked honestly rather than retuned on Holdout.
  - **Equal weights (20% each)** scored **`0.531` Dev / `0.934` Holdout Sharpe**, and our Dev-only `entry × stop-loss` heatmap sits on a **broad green plateau**.
  - **Untuned cross-instrument check:** Same locked `SPY` weights delivered **`+41.76%` (`0.715` Sharpe, `-9.03%` DD vs `-35.62%` B&H)** on **`QQQ`** and **`+7.18%` (`-12.12%` DD vs `-41.07%` B&H)** on **`IWM`**.
- **Multi-Horizon Rank IC (Dev Diagnostic):** Single-asset `pullback_rsi` is positively predictive across `5D–120D` (`+0.197` at 20D, `q_icir = +2.25`), reflecting V-bottom snapbacks in `SPY`; `trend_regime` shows negative 20D IC (`-0.141`) turning positive at `120D` (`+0.049`).

---

## 3. Limits & What We Left Out (and Why)

- **Long-only, cash-secured, daily bars:** No shorting, leverage, options, or intraday execution — keeps fills transparent and auditable.
- **No ML/black-box optimization:** Interpretable weighted factors prevent overfitting on ~1,750 rows and explain every trade cleanly.
- **No post-holdout retuning:** Preserved the `2025–2026` Holdout intact despite discovering `volume_conviction` redundancy via ablation.
- **Other limits:** Excludes ETF dividends and idle-cash interest from core metrics; assumes non-gap stops fill at exact stop minus slippage; single primary instrument (`SPY`).

---

## 4. AI Log (What We Used AI For, What It Got Wrong, What We Changed)

| Area | AI Contribution | Issue / Error Caught | Fix / Decision |
|---|---|---|---|
| **Causal Engine** | Built `BacktestEngine`, factors, and risk loop. | Early risk of full-sample scaling and same-bar Close fills. | Enforced `t` Close → `t+1` Open fills, post-close trailing ratchet, and bit-exact future-mutation `pytest` causality checks. |
| **Data Fetching** | Wrote stdlib Yahoo Finance JSON fetcher. | Bare `urllib` got `HTTP 429`; Stooq returned a JS challenge. | Added `User-Agent` on `query2.finance.yahoo.com` and bundled validated CSVs in `data/` for 100% offline runs. |
| **Environment** | Ran test suite & Playwright video script. | Bare `pytest` hit Anaconda Python 3.12 (ABI mismatch); video script invoked Anaconda `python` instead of Python 3.11 for CLI capture. | Standardized on Python 3.11 (`python -m pytest`) and explicitly pointed `record_walkthrough.py` to Python 3.11 for CLI output. |
| **Factor Redundancy** | Proposed 5 initial factors from intuition. | Assumed `volume_conviction` added orthogonal confirmation; correlation (`r = -0.76` with `pullback_rsi`) and ablation proved it hurt Sharpe. | Kept it honestly in the locked report instead of peeking at Holdout to drop it. |
| **Monte Carlo Wording** | Added 2,000× trade-sequence reshuffling. | Initial draft printed identical 5th–95th terminal equity percentiles (multiplication is commutative). | Reframed Monte Carlo strictly around **Max Drawdown sequence risk** (`p50 = -7.05%`, `p5 = -11.00%`). |
| **Interactive Demo** | Built zero-CDN `dashboard.html` + 1080p MP4 recorder. | Needed XSS-safe escaping, offline embedded charts, and theme contrast. | Added HTML/`</script>` escaping, base64 chart embedding, Light/Dark toggle, sortable Trade Explorer, CSV export, and real Chromium+`ffmpeg` MP4 recording. |
