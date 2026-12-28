# Live Call Prep — Factor5 Trading Decision System

*(Reference notes for the 15-minute final-round call; not part of the one-page summary.)*

## 1. End-to-End Decision Flow (Walkthrough)

1. **Load & dividend-adjust data** (`src/factor5/data.py`): reads `SPY_daily.csv`, `HYG_daily.csv`, `IEF_daily.csv`, scales `Open/High/Low/Close` by `Adj Close / Close` so dividends and bond coupons are included, validates OHLCV invariants, and inner-joins dates (no forward-filled gaps).
2. **Compute five causal factors** (`src/factor5/factors.py`): each uses only bars `<= t` close and scales to `[-1, +1]`: `trend_regime`, `pullback_rsi`, `volatility_regime`, `volume_conviction`, `credit_stress_spread`.
3. **Score & decide** (`src/factor5/decision_engine.py`, `decide()` at `L75`): takes the weighted sum (`score`), applies risk-limit blocks and the `volatility_regime` veto (`L91`), and outputs `BUY`, `SELL`, `HOLD`, or `STAY_OUT` with per-factor contributions.
4. **Simulate next-open fills** (`src/factor5/engine.py`):
   - Bar `t` start: executes any order queued at bar `t-1` close at `Open_t` with slippage + commission.
   - Intraday: checks hard stop and trailing stop (`L285`–`L290`), checking gap-down `Open` before intraday `Low`.
   - Bar `t` close: marks portfolio to market, updates trailing peak strictly post-close, checks `-12%` circuit breaker (`L334`), `-1.5%` daily pause (`L356`–`L383`, blocks `t+1` open), `-5%` monthly pause, then queues next-bar decision (`L395`–`L402`).
5. **Report & audit** (`src/factor5/report.py`, `src/factor5/dashboard.py`): compares against **both** `SPY` buy-and-hold and the constant **exposure-matched (`EM`)** benchmark, saves CSVs, 9 light + 9 dark charts, `BACKTEST_REPORT.md`, and `dashboard.html`.

## 2. Where to Change Each Rule

| Rule | Config (`config/strategy.yaml`) | Code |
|---|---|---|
| Factor weights | `L28`–`L32` (`factors.weights`) | `src/factor5/decision_engine.py` (`normalize_weights`) |
| Entry / exit score thresholds | `L47`–`L48` (`entry_threshold`, `exit_threshold`) | `src/factor5/decision_engine.py` `L107`, `L135` |
| Volatility panic veto | `L50` (`vol_veto_threshold`) | `src/factor5/decision_engine.py` `L91` |
| Position sizing | `L52`–`L54` (`risk_per_trade_pct`, min/max) | `src/factor5/engine.py` `_target_exposure_pct` `L114` |
| Hard stop & trailing stop | `L56`–`L58` (`stop_loss_pct`, trail params) | `src/factor5/engine.py` `L285`–`L290` |
| Trading costs | `L62`–`L63` (`commission_pct`, `slippage_bps`) | `src/factor5/engine.py` `L146`–`L147` |
| Daily pause / monthly pause / breaker | `L71`–`L73` (`targets_and_limits`) | `src/factor5/engine.py` `L334`, `L356`–`L383` |

## 3. Five Likely Live Edits (Exact Lines)

1. **Change entry/exit threshold** (e.g., stricter entry `0.22`):
   - Edit `config/strategy.yaml` `L47` (`entry_threshold: 0.18` -> `0.22`) — or run live: `python -m factor5 run --entry-threshold 0.22 --out reports_tmp`.
2. **Disable or reweight a factor** (e.g., drop `volume_conviction`):
   - Edit `config/strategy.yaml` `L28`–`L32` (set weight to `0.0`; `normalize_weights` automatically renormalizes the rest to `1.0`) — or run: `python -m factor5 run --weights volume_conviction=0.0 --out reports_tmp`.
3. **Widen or tighten the hard stop-loss** (remember: `_target_exposure_pct` also divides by `stop_loss_pct` unless you pass `fixed_position_pct`):
   - Edit `config/strategy.yaml` `L56` (`stop_loss_pct: 2.5` -> `4.0`) — or run: `python -m factor5 run --stop-loss 4.0 --out reports_tmp`.
   - To keep size constant while changing the stop, pass `fixed_position_pct=60.0` into `BacktestEngine(cfg, fixed_position_pct=60.0)`.
4. **Raise trading costs / stress slippage** (e.g., double costs to `32 bps` round-trip):
   - Edit `config/strategy.yaml` `L62`–`L63`, or run: `python -m factor5 run --cost-mult 2.0 --out reports_tmp`.
5. **Run on another bundled ticker** (`QQQ` or `IWM`):
   - Run: `python -m factor5 run --symbol QQQ --out reports_qqq` — no code edits needed.

## 4. Honest Answers to Tough Questions

- **Why does it trail `SPY` buy-and-hold?**
  Two reasons: (1) it averages only `30.6%` exposure (`69.4%` in 0% cash), so even a constant `30.6%` `SPY` blend earns `+36.70%` vs `+152.24%` B&H; and (2) it *also* trails that exposure-matched benchmark (`+18.56%` vs `+36.70%` full, Sharpe `0.488` vs `0.759`) because the tight `-2.5%` stop and trailing exit cut winners and triggered 14 stop-outs (`-23,335` total).
- **Why does it have lower drawdown and beta than B&H?**
  Mostly because it stays in cash almost 70% of the time (`beta = 0.118`). Comparing drawdown directly against 100% B&H without comparing to the exposure-matched benchmark (`-11.56%` vs `-11.28%` EM full, `-3.71%` vs `-5.86%` EM holdout) overstates risk control.
- **Did all five factors help?**
  No, and breaker-off ablation shows mixed effects across segments: `credit_stress_spread` (`HYG/IEF`) hurt Dev (`+0.483` Sharpe when dropped) and helped Holdout (`-0.419`); `volatility_regime` helped Dev slightly (`-0.099`) and hurt Holdout strongly (`+0.952`); `volume_conviction` hurt both (`+0.398` Dev, `+0.145` Holdout). We did not retune after seeing the holdout.
- **Do you have statistical significance?**
  No. Holdout has only `7` trades, and its Sharpe 95% block-bootstrap CI is `[-0.433, 1.798]` (covers zero). Full CI is `[-0.268, 1.174]` (also covers zero).
- **Why didn't you fix the `-2.5%` stop once you saw it hurt?**
  Because we already looked at the `2025–2026` holdout. Changing the stop now would be tuning to seen data.
