"""Explainable composite decision engine with factor attribution and ASCII waterfall."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, Optional

import numpy as np
import pandas as pd

from .factors import FACTOR_NAMES


@dataclass
class Decision:
    """Single-bar decision output carrying full per-factor audit attribution."""

    action: str  # BUY, SELL, HOLD, STAY_OUT
    score: float
    reason: str
    factor_values: Dict[str, float] = field(default_factory=dict)
    contributions: Dict[str, float] = field(default_factory=dict)
    vetoed: bool = False


def normalize_weights(
    weights: Dict[str, float],
    active_factors: Optional[Iterable[str]] = None,
) -> Dict[str, float]:
    """Filter to active factors and renormalize weights to sum to 1.0."""
    chosen = list(active_factors) if active_factors is not None else list(FACTOR_NAMES)
    filtered = {k: float(weights[k]) for k in chosen if k in weights and float(weights[k]) > 0}
    total = sum(filtered.values())
    if total <= 0:
        raise ValueError("Active factor weights must sum to a positive number")
    return {k: v / total for k, v in filtered.items()}


class DecisionEngine:
    """Combines weighted causal factors into BUY / SELL / HOLD / STAY_OUT with reasons."""

    def __init__(
        self,
        weights: Dict[str, float],
        entry_threshold: float = 0.18,
        exit_threshold: float = -0.10,
        vol_veto_threshold: float = -0.70,
        active_factors: Optional[Iterable[str]] = None,
    ):
        self.raw_weights = dict(weights)
        self.weights = normalize_weights(weights, active_factors=active_factors)
        self.entry_threshold = float(entry_threshold)
        self.exit_threshold = float(exit_threshold)
        self.vol_veto_threshold = float(vol_veto_threshold)

    def score_row(self, row: pd.Series) -> tuple[float, Dict[str, float], Dict[str, float], bool]:
        values: Dict[str, float] = {}
        contribs: Dict[str, float] = {}
        total = 0.0
        for name, weight in self.weights.items():
            val = row.get(name, np.nan)
            if pd.isna(val):
                return float("nan"), {}, {}, False
            fv = float(val)
            c = weight * fv
            values[name] = fv
            contribs[name] = c
            total += c
        return float(total), values, contribs, True

    @staticmethod
    def _format_summary(values: Dict[str, float], contribs: Dict[str, float]) -> str:
        ordered = sorted(contribs.items(), key=lambda kv: abs(kv[1]), reverse=True)
        return "; ".join(f"{k}={values[k]:+.2f} (c={c:+.3f})" for k, c in ordered)

    def decide(
        self,
        row: pd.Series,
        in_position: bool,
        blocked_reason: Optional[str] = None,
    ) -> Decision:
        score, values, contribs, ready = self.score_row(row)
        if not ready:
            return Decision(
                action="HOLD" if in_position else "STAY_OUT",
                score=0.0,
                reason="Warmup: waiting for trailing indicator history",
            )

        summary = self._format_summary(values, contribs)
        vol_val = row.get("volatility_regime", np.nan)
        vol_veto = (
            "volatility_regime" in self.weights
            and not pd.isna(vol_val)
            and float(vol_val) < self.vol_veto_threshold
        )

        if not in_position:
            if blocked_reason:
                return Decision(
                    action="STAY_OUT",
                    score=score,
                    reason=f"Blocked by risk limit ({blocked_reason}) | score={score:+.3f} | {summary}",
                    factor_values=values,
                    contributions=contribs,
                    vetoed=True,
                )
            if score >= self.entry_threshold:
                if vol_veto:
                    return Decision(
                        action="STAY_OUT",
                        score=score,
                        reason=(
                            f"Volatility veto ({float(vol_val):+.2f} < {self.vol_veto_threshold:+.2f}) "
                            f"blocked entry | score={score:+.3f} | {summary}"
                        ),
                        factor_values=values,
                        contributions=contribs,
                        vetoed=True,
                    )
                return Decision(
                    action="BUY",
                    score=score,
                    reason=f"Score {score:+.3f} >= entry {self.entry_threshold:+.2f} | {summary}",
                    factor_values=values,
                    contributions=contribs,
                )
            return Decision(
                action="STAY_OUT",
                score=score,
                reason=f"Score {score:+.3f} < entry {self.entry_threshold:+.2f} | {summary}",
                factor_values=values,
                contributions=contribs,
            )

        if score <= self.exit_threshold:
            return Decision(
                action="SELL",
                score=score,
                reason=f"Signal exit: score {score:+.3f} <= exit {self.exit_threshold:+.2f} | {summary}",
                factor_values=values,
                contributions=contribs,
            )
        return Decision(
            action="HOLD",
            score=score,
            reason=f"Hold: score {score:+.3f} > exit {self.exit_threshold:+.2f} | {summary}",
            factor_values=values,
            contributions=contribs,
        )


def format_waterfall(date_str: str, close_price: float, decision: Decision, weights: Dict[str, float]) -> str:
    """Render a crisp ASCII factor contribution waterfall for CLI `explain`."""
    lines = [
        f"=== Factor5 Decision Waterfall — {date_str} (Close: ${close_price:.2f}) ===",
        f"  Action          : {decision.action}",
        f"  Composite Score : {decision.score:+.3f}",
        "-" * 74,
        f"  {'Factor':<24} {'Raw':>7} {'Weight':>7} {'Contrib':>9}  Bar",
    ]
    for name, contrib in sorted(decision.contributions.items(), key=lambda kv: abs(kv[1]), reverse=True):
        raw = decision.factor_values[name]
        w = weights.get(name, 0.0)
        bar_len = int(round(min(abs(contrib) / 0.25, 1.0) * 18))
        bar_char = "+" if contrib >= 0 else "-"
        bar = (bar_char * bar_len).ljust(18)
        lines.append(f"  {name:<24} {raw:+7.2f} {w:7.2f} {contrib:+9.3f}  [{bar}]")
    lines.append("-" * 74)
    lines.append(f"  Reason: {decision.reason}")
    return "\n".join(lines)
