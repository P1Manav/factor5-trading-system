"""Cash-secured long-only portfolio accounting (integer shares, explicit commissions)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass
class Fill:
    """Immutable execution receipt."""

    side: str
    symbol: str
    shares: int
    fill_price: float
    gross_value: float
    commission: float
    cash_delta: float


class Portfolio:
    """Tracks cash balance and integer-share holdings for a single or multi-symbol universe."""

    def __init__(self, initial_capital: float, symbol: str):
        if initial_capital <= 0:
            raise ValueError("initial_capital must be positive")
        self.initial_capital = float(initial_capital)
        self.cash = float(initial_capital)
        self.symbol = symbol
        self.shares = 0

    @property
    def in_position(self) -> bool:
        return self.shares > 0

    def equity(self, mark_price: float) -> float:
        return self.cash + self.shares * float(mark_price)

    def buy(self, fill_price: float, commission_rate: float, budget: float) -> Fill | None:
        """Purchase maximum affordable integer shares within min(cash, budget) including commission."""
        if fill_price <= 0 or budget <= 0:
            return None
        available = min(self.cash, float(budget))
        unit_cost = fill_price * (1.0 + commission_rate)
        qty = int(available // unit_cost)
        if qty <= 0:
            return None
        gross = qty * fill_price
        comm = gross * commission_rate
        total_out = gross + comm
        self.cash -= total_out
        self.shares += qty
        return Fill(
            side="BUY",
            symbol=self.symbol,
            shares=qty,
            fill_price=fill_price,
            gross_value=gross,
            commission=comm,
            cash_delta=-total_out,
        )

    def sell_all(self, fill_price: float, commission_rate: float) -> Fill | None:
        """Liquidate the entire open position and credit net proceeds after commission."""
        if self.shares <= 0 or fill_price <= 0:
            return None
        qty = self.shares
        gross = qty * fill_price
        comm = gross * commission_rate
        net_in = gross - comm
        self.cash += net_in
        self.shares = 0
        return Fill(
            side="SELL",
            symbol=self.symbol,
            shares=qty,
            fill_price=fill_price,
            gross_value=gross,
            commission=comm,
            cash_delta=net_in,
        )

    def state(self, mark_price: float) -> Dict[str, float]:
        eq = self.equity(mark_price)
        return {
            "cash": self.cash,
            "shares": float(self.shares),
            "equity": eq,
            "exposure_pct": ((eq - self.cash) / eq) * 100.0 if eq > 0 else 0.0,
        }
