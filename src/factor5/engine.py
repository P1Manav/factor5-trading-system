"""Strictly causal next-bar-open backtest simulation engine.

Guarantees:
  - Signals at bar t Close ALWAYS execute at bar t+1 Open (zero lookahead).
  - Both commission (%) and slippage (bps) are charged on every BUY and SELL fill.
  - Stop-loss / trailing-stop check Open gap-downs first, then intraday Low conservatively.
  - Trailing peak updates strictly after bar Close (zero intraday hindsight).
  - Daily loss limit, monthly loss limit, and permanent max-drawdown circuit breaker are enforced.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional

import numpy as np
import pandas as pd

from .decision_engine import Decision, DecisionEngine
from .portfolio import Portfolio


@dataclass
class PendingOrder:
    action: str  # BUY | SELL
    decision: Decision
    signal_date: pd.Timestamp
    target_pct: float = 0.0
    exit_type: str = "SIGNAL"


def compute_portfolio_metrics(equity: pd.Series, initial_capital: float, num_trades: int) -> Dict[str, float]:
    """Compute core risk/return metrics directly from a daily equity curve."""
    pv = equity.astype(float).values
    if len(pv) < 2:
        return {
            "Total Return (%)": 0.0,
            "Annualized Return (%)": 0.0,
            "Annualized Volatility (%)": 0.0,
            "Sharpe Ratio": 0.0,
            "Sortino Ratio": 0.0,
            "Calmar Ratio": 0.0,
            "Max Drawdown (%)": 0.0,
            "VaR 95% (%)": 0.0,
            "Expected Shortfall 95% (%)": 0.0,
            "Expected Shortfall 99% (%)": 0.0,
            "Total Trades": float(num_trades),
            "Final Portfolio ($)": float(pv[-1]) if len(pv) else float(initial_capital),
        }

    rets = np.diff(pv) / pv[:-1]
    n_years = len(pv) / 252.0
    tot_ret = ((pv[-1] / initial_capital) - 1.0) * 100.0
    ann_ret = (((pv[-1] / initial_capital) ** (1.0 / n_years)) - 1.0) * 100.0 if n_years > 0 else 0.0
    vol = float(np.std(rets, ddof=1) * np.sqrt(252.0) * 100.0) if len(rets) > 1 else 0.0
    sharpe = float((np.mean(rets) / np.std(rets, ddof=1)) * np.sqrt(252.0)) if np.std(rets, ddof=1) > 0 else 0.0

    downside_sq = np.minimum(rets, 0.0) ** 2
    downside_dev = float(np.sqrt(np.mean(downside_sq)))
    sortino = float((np.mean(rets) / downside_dev) * np.sqrt(252.0)) if downside_dev > 0 else 0.0

    cummax = np.maximum.accumulate(pv)
    dd = ((pv - cummax) / cummax) * 100.0
    max_dd = float(np.min(dd))
    calmar = (ann_ret / abs(max_dd)) if max_dd < 0 else 0.0

    var95 = float(np.percentile(rets, 5.0) * 100.0)
    tail95 = rets[rets <= np.percentile(rets, 5.0)]
    tail99 = rets[rets <= np.percentile(rets, 1.0)]
    es95 = float(np.mean(tail95) * 100.0) if len(tail95) else 0.0
    es99 = float(np.mean(tail99) * 100.0) if len(tail99) else 0.0

    return {
        "Total Return (%)": round(tot_ret, 4),
        "Annualized Return (%)": round(ann_ret, 4),
        "Annualized Volatility (%)": round(vol, 4),
        "Sharpe Ratio": round(sharpe, 4),
        "Sortino Ratio": round(sortino, 4),
        "Calmar Ratio": round(calmar, 4),
        "Max Drawdown (%)": round(max_dd, 4),
        "VaR 95% (%)": round(var95, 4),
        "Expected Shortfall 95% (%)": round(es95, 4),
        "Expected Shortfall 99% (%)": round(es99, 4),
        "Total Trades": float(num_trades),
        "Final Portfolio ($)": round(float(pv[-1]), 2),
    }


class BacktestEngine:
    """Runs a deterministic causal simulation for a given date range and factor subset."""

    def __init__(
        self,
        cfg: Dict[str, Any],
        active_factors: Optional[Iterable[str]] = None,
        weight_override: Optional[Dict[str, float]] = None,
        fixed_position_pct: Optional[float] = None,
    ):
        self.cfg = cfg
        self.symbol = cfg["product"]["symbol"]
        self.strat = cfg["strategy"]
        self.costs = cfg["costs"]
        self.limits = cfg["targets_and_limits"]
        self.fixed_position_pct = fixed_position_pct
        weights = weight_override if weight_override is not None else cfg["factors"]["weights"]

        self.decision_engine = DecisionEngine(
            weights=weights,
            entry_threshold=self.strat["entry_threshold"],
            exit_threshold=self.strat["exit_threshold"],
            vol_veto_threshold=self.strat["vol_veto_threshold"],
            active_factors=active_factors,
        )

    def _target_exposure_pct(self, score: float) -> float:
        if self.fixed_position_pct is not None:
            return float(self.fixed_position_pct)
        stop_pct = max(float(self.strat["stop_loss_pct"]), 0.1)
        risk_pct = float(self.strat["risk_per_trade_pct"])
        base_pct = (risk_pct / stop_pct) * 100.0
        conviction = float(np.clip(score / 0.50, 0.0, 1.0))
        scaled = base_pct * (0.65 + 0.55 * conviction)
        return float(
            np.clip(
                scaled,
                float(self.strat["min_position_pct"]),
                float(self.strat["max_position_pct"]),
            )
        )

    def run(
        self,
        asset_df: pd.DataFrame,
        factors_df: pd.DataFrame,
        start_date: str,
        end_date: str,
        cost_multiplier: float = 1.0,
    ) -> Dict[str, Any]:
        dates = asset_df.index[
            (asset_df.index >= pd.Timestamp(start_date))
            & (asset_df.index <= pd.Timestamp(end_date))
        ]
        if len(dates) < 2:
            raise ValueError(f"Insufficient bars between {start_date} and {end_date}")

        init_cap = float(self.strat["initial_capital"])
        comm_rate = (float(self.costs["commission_pct"]) / 100.0) * cost_multiplier
        slip_rate = (float(self.costs["slippage_bps"]) / 10_000.0) * cost_multiplier

        stop_loss_pct = float(self.strat["stop_loss_pct"]) / 100.0
        trail_act_pct = float(self.strat["trailing_activation_pct"]) / 100.0
        trail_stop_pct = float(self.strat["trailing_stop_pct"]) / 100.0
        stop_cooldown_days = int(self.strat["stop_cooldown_days"])

        daily_loss_lim = float(self.limits["daily_loss_limit_pct"])
        monthly_loss_lim = float(self.limits["monthly_loss_limit_pct"])
        max_dd_lim = float(self.limits["max_overall_drawdown_pct"])

        portfolio = Portfolio(init_cap, symbol=self.symbol)

        entry_date: Optional[pd.Timestamp] = None
        entry_fill_price = 0.0
        entry_cost_total = 0.0
        entry_commission = 0.0
        entry_reason = ""
        entry_score = 0.0
        entry_target_pct = 0.0
        entry_factors: Dict[str, float] = {}
        entry_contribs: Dict[str, float] = {}
        highest_close = 0.0
        trailing_active = False
        pending: Optional[PendingOrder] = None

        peak_equity = init_cap
        prev_equity = init_cap
        current_month: Optional[tuple[int, int]] = None
        month_start_equity = init_cap
        month_paused = False
        cooldown_left = 0
        halted = False
        halt_date: Optional[str] = None
        total_commissions = 0.0
        veto_count = 0

        limit_events: List[Dict[str, Any]] = []
        closed_trades: List[Dict[str, Any]] = []
        equity_rows: List[Dict[str, Any]] = []
        decision_rows: List[Dict[str, Any]] = []

        def _close_pos(exec_dt: pd.Timestamp, raw_price: float, exit_type: str, exit_reason: str) -> None:
            nonlocal entry_date, entry_fill_price, entry_cost_total, entry_commission
            nonlocal entry_reason, entry_score, entry_target_pct, entry_factors, entry_contribs
            nonlocal highest_close, trailing_active, cooldown_left, total_commissions

            if not portfolio.in_position:
                return
            fill_price = raw_price * (1.0 - slip_rate)
            receipt = portfolio.sell_all(fill_price, comm_rate)
            if receipt is None:
                return
            total_commissions += receipt.commission
            pnl = receipt.cash_delta - entry_cost_total
            pnl_pct = (pnl / entry_cost_total) * 100.0 if entry_cost_total > 0 else 0.0
            hold_days = (exec_dt - entry_date).days if entry_date is not None else 0

            row: Dict[str, Any] = {
                "trade_id": len(closed_trades) + 1,
                "entry_date": entry_date.strftime("%Y-%m-%d") if entry_date is not None else "",
                "exit_date": exec_dt.strftime("%Y-%m-%d"),
                "symbol": self.symbol,
                "shares": receipt.shares,
                "entry_price": round(entry_fill_price, 4),
                "exit_price": round(fill_price, 4),
                "entry_cost": round(entry_cost_total, 2),
                "exit_proceeds": round(receipt.cash_delta, 2),
                "commission_paid": round(entry_commission + receipt.commission, 2),
                "pnl_dollars": round(pnl, 2),
                "pnl_pct": round(pnl_pct, 4),
                "holding_days": hold_days,
                "position_pct": round(entry_target_pct, 2),
                "entry_score": round(entry_score, 4),
                "exit_type": exit_type,
                "entry_reason": entry_reason,
                "exit_reason": exit_reason,
            }
            for fname, fval in entry_factors.items():
                row[f"entry_{fname}"] = round(fval, 4)
            for fname, cval in entry_contribs.items():
                row[f"contrib_{fname}"] = round(cval, 4)
            closed_trades.append(row)

            if exit_type == "STOP_LOSS":
                cooldown_left = stop_cooldown_days

            entry_date = None
            entry_fill_price = 0.0
            entry_cost_total = 0.0
            entry_commission = 0.0
            entry_reason = ""
            entry_score = 0.0
            entry_target_pct = 0.0
            entry_factors = {}
            entry_contribs = {}
            highest_close = 0.0
            trailing_active = False

        for dt_idx in dates:
            bar = asset_df.loc[dt_idx]
            frow = factors_df.loc[dt_idx]
            b_open = float(bar["Open"])
            b_low = float(bar["Low"])
            b_close = float(bar["Close"])

            ym = (dt_idx.year, dt_idx.month)
            if current_month != ym:
                current_month = ym
                month_start_equity = prev_equity
                month_paused = False

            # 1. Fill pending order queued at previous Close -> today's Open
            if pending is not None:
                if pending.action == "SELL" and portfolio.in_position:
                    _close_pos(dt_idx, b_open, pending.exit_type, pending.decision.reason)
                elif pending.action == "BUY" and not portfolio.in_position and not halted:
                    fill_price = b_open * (1.0 + slip_rate)
                    eq_open = portfolio.equity(b_open)
                    budget = min(portfolio.cash, eq_open * (pending.target_pct / 100.0))
                    receipt = portfolio.buy(fill_price, comm_rate, budget)
                    if receipt is not None:
                        total_commissions += receipt.commission
                        entry_date = dt_idx
                        entry_fill_price = fill_price
                        entry_cost_total = -receipt.cash_delta
                        entry_commission = receipt.commission
                        entry_reason = pending.decision.reason
                        entry_score = pending.decision.score
                        entry_target_pct = pending.target_pct
                        entry_factors = dict(pending.decision.factor_values)
                        entry_contribs = dict(pending.decision.contributions)
                        highest_close = b_open
                        trailing_active = False
                pending = None

            # 2. Check stop-loss / trailing-stop (gap-down Open checked before intraday Low)
            if portfolio.in_position:
                active_stop = entry_fill_price * (1.0 - stop_loss_pct)
                exit_kind = "STOP_LOSS"
                if trailing_active:
                    trail_stop = highest_close * (1.0 - trail_stop_pct)
                    if trail_stop > active_stop:
                        active_stop = trail_stop
                        exit_kind = "TRAILING_STOP"

                if b_open <= active_stop:
                    _close_pos(
                        dt_idx,
                        b_open,
                        exit_kind,
                        (
                            f"{exit_kind} gap-down at Open {b_open:.2f} <= stop {active_stop:.2f} "
                            f"(entry={entry_fill_price:.2f}, peak_close={highest_close:.2f})"
                        ),
                    )
                elif b_low <= active_stop:
                    _close_pos(
                        dt_idx,
                        active_stop,
                        exit_kind,
                        (
                            f"{exit_kind} intraday Low {b_low:.2f} <= stop {active_stop:.2f} "
                            f"(entry={entry_fill_price:.2f}, peak_close={highest_close:.2f})"
                        ),
                    )

            # 3. End-of-day mark-to-market & strictly post-close trailing ratchet
            state = portfolio.state(b_close)
            equity = state["equity"]
            if portfolio.in_position:
                if b_close > highest_close:
                    highest_close = b_close
                if (b_close / entry_fill_price - 1.0) >= trail_act_pct:
                    trailing_active = True

            if equity > peak_equity:
                peak_equity = equity
            dd_pct = ((equity - peak_equity) / peak_equity) * 100.0 if peak_equity > 0 else 0.0
            day_ret_pct = ((equity - prev_equity) / prev_equity) * 100.0 if prev_equity > 0 else 0.0
            mtd_ret_pct = (
                ((equity - month_start_equity) / month_start_equity) * 100.0
                if month_start_equity > 0
                else 0.0
            )

            # 4. Enforce loss limits & permanent overall circuit breaker
            if not halted and dd_pct <= -max_dd_lim:
                halted = True
                halt_date = dt_idx.strftime("%Y-%m-%d")
                limit_events.append(
                    {
                        "date": halt_date,
                        "event": "MAX_DRAWDOWN_CIRCUIT_BREAKER",
                        "detail": f"DD {dd_pct:.2f}% breached -{max_dd_lim:.2f}% limit; permanently halted.",
                    }
                )
                if portfolio.in_position:
                    pending = PendingOrder(
                        action="SELL",
                        decision=Decision(
                            action="SELL",
                            score=0.0,
                            reason=f"Circuit breaker triggered: DD {dd_pct:.2f}% <= -{max_dd_lim:.2f}%",
                        ),
                        signal_date=dt_idx,
                        exit_type="CIRCUIT_BREAKER",
                    )

            daily_pause_this_close = False
            if day_ret_pct <= -daily_loss_lim:
                daily_pause_this_close = True
                limit_events.append(
                    {
                        "date": dt_idx.strftime("%Y-%m-%d"),
                        "event": "DAILY_LOSS_LIMIT",
                        "detail": f"Daily return {day_ret_pct:.2f}% breached -{daily_loss_lim:.2f}% limit.",
                    }
                )

            if not month_paused and mtd_ret_pct <= -monthly_loss_lim:
                month_paused = True
                limit_events.append(
                    {
                        "date": dt_idx.strftime("%Y-%m-%d"),
                        "event": "MONTHLY_LOSS_LIMIT",
                        "detail": f"MTD return {mtd_ret_pct:.2f}% breached -{monthly_loss_lim:.2f}% limit.",
                    }
                )

            # 5. Compute decision for next bar Open
            blocked_reason: Optional[str] = None
            if halted:
                blocked_reason = f"circuit_breaker_since_{halt_date}"
            elif month_paused:
                blocked_reason = f"monthly_loss_limit_{mtd_ret_pct:.2f}%"
            elif daily_pause_this_close:
                blocked_reason = "daily_loss_limit_cooldown"
            elif cooldown_left > 0:
                blocked_reason = f"stop_loss_cooldown_{cooldown_left}d"

            if pending is None:
                dec = self.decision_engine.decide(
                    frow, in_position=portfolio.in_position, blocked_reason=blocked_reason
                )
                if dec.vetoed:
                    veto_count += 1
                if dec.action == "BUY" and not portfolio.in_position:
                    pending = PendingOrder(
                        action="BUY",
                        decision=dec,
                        signal_date=dt_idx,
                        target_pct=self._target_exposure_pct(dec.score),
                    )
                elif dec.action == "SELL" and portfolio.in_position:
                    pending = PendingOrder(
                        action="SELL",
                        decision=dec,
                        signal_date=dt_idx,
                        exit_type="SIGNAL",
                    )
            else:
                dec = pending.decision

            decision_rows.append(
                {
                    "date": dt_idx.strftime("%Y-%m-%d"),
                    "close": round(b_close, 4),
                    "score": round(dec.score, 4),
                    "action": dec.action,
                    "in_position": int(portfolio.in_position),
                    "vetoed": int(dec.vetoed),
                    "reason": dec.reason,
                    "trend_regime": round(float(frow["trend_regime"]), 4) if pd.notna(frow["trend_regime"]) else None,
                    "pullback_rsi": round(float(frow["pullback_rsi"]), 4) if pd.notna(frow["pullback_rsi"]) else None,
                    "volatility_regime": round(float(frow["volatility_regime"]), 4) if pd.notna(frow["volatility_regime"]) else None,
                    "volume_conviction": round(float(frow["volume_conviction"]), 4) if pd.notna(frow["volume_conviction"]) else None,
                    "credit_stress_spread": round(float(frow["credit_stress_spread"]), 4) if pd.notna(frow["credit_stress_spread"]) else None,
                }
            )
            equity_rows.append(
                {
                    "date": dt_idx,
                    "equity": equity,
                    "cash": state["cash"],
                    "shares": int(state["shares"]),
                    "close": b_close,
                    "drawdown_pct": dd_pct,
                    "daily_ret_pct": day_ret_pct,
                    "exposure_pct": state["exposure_pct"],
                    "score": dec.score,
                    "halted": int(halted),
                }
            )

            if cooldown_left > 0:
                cooldown_left -= 1
            prev_equity = equity

        open_position = None
        if portfolio.in_position:
            last_dt = dates[-1]
            last_close = float(asset_df.loc[last_dt, "Close"])
            mtm_val = portfolio.shares * last_close
            unr = mtm_val - entry_cost_total
            open_position = {
                "entry_date": entry_date.strftime("%Y-%m-%d") if entry_date else "",
                "as_of_date": last_dt.strftime("%Y-%m-%d"),
                "shares": portfolio.shares,
                "entry_price": round(entry_fill_price, 4),
                "mark_price": round(last_close, 4),
                "unrealized_pnl_dollars": round(unr, 2),
                "unrealized_pnl_pct": round((unr / entry_cost_total) * 100.0, 2) if entry_cost_total else 0.0,
            }

        eq_df = pd.DataFrame(equity_rows).set_index("date")
        trades_df = pd.DataFrame(closed_trades)
        decisions_df = pd.DataFrame(decision_rows)

        metrics = compute_portfolio_metrics(eq_df["equity"], init_cap, len(closed_trades))
        if len(closed_trades) > 0:
            wins = trades_df[trades_df["pnl_dollars"] > 0]
            losses = trades_df[trades_df["pnl_dollars"] <= 0]
            gross_win = float(wins["pnl_dollars"].sum()) if len(wins) else 0.0
            gross_loss = abs(float(losses["pnl_dollars"].sum())) if len(losses) else 0.0
            avg_win = float(wins["pnl_pct"].mean()) if len(wins) else 0.0
            avg_loss = abs(float(losses["pnl_pct"].mean())) if len(losses) else 0.0
            win_rate = len(wins) / len(closed_trades)
            metrics["Win Rate (%)"] = round(win_rate * 100.0, 2)
            metrics["Profit Factor"] = round(gross_win / gross_loss, 3) if gross_loss > 0 else float("inf")
            metrics["Avg Win (%)"] = round(avg_win, 3)
            metrics["Avg Loss (%)"] = round(-avg_loss, 3)
            metrics["Payoff Ratio"] = round(avg_win / avg_loss, 3) if avg_loss > 0 else float("inf")
            metrics["Expectancy (%)"] = round(float(trades_df["pnl_pct"].mean()), 3)
            metrics["Best Trade (%)"] = round(float(trades_df["pnl_pct"].max()), 3)
            metrics["Worst Trade (%)"] = round(float(trades_df["pnl_pct"].min()), 3)
            metrics["Avg Holding Days"] = round(float(trades_df["holding_days"].mean()), 1)
            # Compute actual loss as % of pre-entry equity (shows impact of gaps, costs, conviction scaling)
            eq_losses = []
            for _, tr in trades_df.iterrows():
                prior = eq_df.loc[eq_df.index < pd.Timestamp(tr["entry_date"]), "equity"]
                pre_eq = float(prior.iloc[-1]) if len(prior) else init_cap
                eq_losses.append((float(tr["pnl_dollars"]) / pre_eq) * 100.0 if pre_eq > 0 else 0.0)
            trades_df["equity_pnl_pct"] = [round(x, 4) for x in eq_losses]
            metrics["Worst Equity Loss (%)"] = round(float(min(eq_losses)), 3)
            metrics["Trades Worse Than Stop Trigger"] = int((trades_df["pnl_pct"] < -float(self.strat["stop_loss_pct"])).sum())
            metrics["Trades Worse Than Target Risk"] = int((trades_df["equity_pnl_pct"] < -float(self.strat["risk_per_trade_pct"])).sum())
        else:
            for k in (
                "Win Rate (%)", "Profit Factor", "Avg Win (%)", "Avg Loss (%)",
                "Payoff Ratio", "Expectancy (%)", "Best Trade (%)", "Worst Trade (%)",
                "Avg Holding Days", "Worst Equity Loss (%)",
            ):
                metrics[k] = 0.0
            metrics["Trades Worse Than Stop Trigger"] = 0
            metrics["Trades Worse Than Target Risk"] = 0

        metrics["Avg Exposure (%)"] = round(float(eq_df["exposure_pct"].mean()), 2)
        metrics["Time in Market (%)"] = round(float((eq_df["shares"] > 0).mean() * 100.0), 2)
        metrics["Total Commissions ($)"] = round(total_commissions, 2)
        metrics["Vetoed Signals"] = int(veto_count)
        metrics["Circuit Breaker Triggered"] = bool(halted)
        metrics["Circuit Breaker Date"] = halt_date or ""

        # Buy-and-Hold benchmark (same window, entry cost applied)
        bh_shares = init_cap / (float(asset_df.loc[dates[0], "Open"]) * (1.0 + slip_rate + comm_rate))
        eq_df["bh_equity"] = bh_shares * eq_df["close"]
        bh_metrics = compute_portfolio_metrics(eq_df["bh_equity"], init_cap, 1)

        # Exposure-matched benchmark: constant SPY weight = strategy's average exposure in this segment, rest 0% cash
        avg_w = float(eq_df["exposure_pct"].mean()) / 100.0
        bh_ret = eq_df["bh_equity"].pct_change().fillna(0.0).values
        em_eq = init_cap * np.cumprod(1.0 + avg_w * bh_ret)
        eq_df["em_equity"] = em_eq
        em_metrics = compute_portfolio_metrics(eq_df["em_equity"], init_cap, 0)
        em_metrics["Avg Exposure (%)"] = round(avg_w * 100.0, 2)

        return {
            "window": f"{start_date} -> {end_date}",
            "weights": dict(self.decision_engine.weights),
            "commission_pct": comm_rate * 100.0,
            "slippage_bps": slip_rate * 10_000.0,
            "metrics": metrics,
            "benchmark_metrics": bh_metrics,
            "exposure_matched_metrics": em_metrics,
            "targets": self._target_summary(eq_df, init_cap, limit_events),
            "equity_curve": eq_df,
            "trades": trades_df,
            "decisions": decisions_df,
            "limit_events": limit_events,
            "open_position": open_position,
        }

    def _target_summary(
        self,
        eq_df: pd.DataFrame,
        init_cap: float,
        limit_events: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        d_tgt = float(self.limits["daily_profit_target_pct"])
        w_tgt = float(self.limits["weekly_profit_target_pct"])
        m_tgt = float(self.limits["monthly_profit_target_pct"])

        # Include first day/week/month by anchoring returns to initial_capital
        d_series = eq_df["equity"].astype(float)
        d_prev = d_series.shift(1).fillna(init_cap)
        d_ret = ((d_series / d_prev) - 1.0) * 100.0

        w_end = d_series.resample("W-FRI").last().dropna()
        w_prev = w_end.shift(1).fillna(init_cap)
        w_ret = ((w_end / w_prev) - 1.0) * 100.0

        m_end = d_series.resample("ME").last().dropna()
        m_prev = m_end.shift(1).fillna(init_cap)
        m_ret = ((m_end / m_prev) - 1.0) * 100.0

        def _pack(s: pd.Series, tgt: float) -> Dict[str, Any]:
            if len(s) == 0:
                return {"periods": 0, "hit_count": 0, "hit_rate_pct": 0.0, "avg_return_pct": 0.0, "target_pct": tgt}
            hits = int((s >= tgt).sum())
            return {
                "periods": int(len(s)),
                "hit_count": hits,
                "hit_rate_pct": round((hits / len(s)) * 100.0, 2),
                "avg_return_pct": round(float(s.mean()), 4),
                "target_pct": tgt,
            }

        counts: Dict[str, int] = {}
        for ev in limit_events:
            counts[ev["event"]] = counts.get(ev["event"], 0) + 1

        return {
            "daily": _pack(d_ret, d_tgt),
            "weekly": _pack(w_ret, w_tgt),
            "monthly": _pack(m_ret, m_tgt),
            "limit_event_counts": counts,
        }
