"""Competition rules that admins can change. Undecided rules are settings, not hard-coded."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Optional

from .models import SecurityKind


class InitialPriceMode(str, Enum):
    # Requested convention: portfolios submitted before Monday fill at the previous Friday close.
    # FAIRNESS WARNING: Friday closes are already known when students submit, so weekend news
    # gives an advantage. See FAIRNESS_WARNINGS below.
    PREVIOUS_FRIDAY_CLOSE = "PREVIOUS_FRIDAY_CLOSE"
    # Alternative: each security fills at its first official close after submission.
    NEXT_CLOSE = "NEXT_CLOSE"


class WindowPriceMode(str, Enum):
    # Default: each order fills at the first official close of its exchange strictly after submission.
    NEXT_CLOSE = "NEXT_CLOSE"
    # Alternative: fill at the close of the window's designated trading day (must be after submission).
    DESIGNATED_DAY_CLOSE = "DESIGNATED_DAY_CLOSE"


class TradingMode(str, Enum):
    # Monthly trading windows: orders only while a window is open (the original brief).
    WINDOWS = "WINDOWS"
    # Trading any time during the competition; every order fills at its market's next close.
    CONTINUOUS = "CONTINUOUS"


FAIRNESS_WARNINGS = {
    InitialPriceMode.PREVIOUS_FRIDAY_CLOSE: (
        "Initial portfolios fill at the previous Friday close, which is already known when "
        "students submit. Anyone can react to news released after Friday's close (look-ahead). "
        "Safer alternative: NEXT_CLOSE (fill at the first close after submission), or close "
        "submissions before Friday's first market close."
    ),
}


@dataclass(frozen=True)
class CompetitionSettings:
    launch_date: date  # the Monday the competition starts
    initial_deadline: datetime  # UTC; initial portfolios must be submitted before this
    end_date: Optional[date] = None
    starting_capital: Decimal = Decimal("1000000")
    max_holdings: int = 10
    max_position_weight: Optional[Decimal] = None  # e.g. Decimal("0.3"); None = no cap
    fractional_shares: bool = False
    transaction_cost_bps: Decimal = Decimal("0")
    transaction_cost_cap_usd: Optional[Decimal] = None  # e.g. Decimal("10"): fee never above this per trade
    trading_mode: TradingMode = TradingMode.WINDOWS
    initial_price_mode: InitialPriceMode = InitialPriceMode.PREVIOUS_FRIDAY_CLOSE
    window_price_mode: WindowPriceMode = WindowPriceMode.NEXT_CLOSE
    allow_historical_prices: bool = False  # admin override to allow already-known closes
    max_stale_days: int = 5  # global trading days a price/FX may be carried forward before alert
    max_fill_delay_days: int = 5  # trading days after window close before an unfilled order is rejected
    risk_penalty_lambda: Decimal = Decimal("0.5")
    min_risk_observations: int = 63
    annualization_days: int = 252
    # buys need at least this average daily traded value (USD); 0 = off. Sells are never checked.
    min_daily_value_usd: Decimal = Decimal("1000000")
    # share of every dividend withheld as tax (everyone, benchmarks included); locked after launch
    dividend_tax_rate: Decimal = Decimal("0.15")
    allowed_kinds: frozenset = field(
        default_factory=lambda: frozenset(
            {SecurityKind.EQUITY, SecurityKind.ETF, SecurityKind.LEVERAGED_ETF}
        )
    )

    def __post_init__(self) -> None:
        if self.launch_date.weekday() != 0:
            raise ValueError("launch_date must be a Monday")
        if self.initial_deadline.tzinfo is None:
            raise ValueError("initial_deadline must be timezone-aware UTC")
        if self.max_holdings < 1:
            raise ValueError("max_holdings must be >= 1")
        if self.max_position_weight is not None and not (
            Decimal("0") < self.max_position_weight <= Decimal("1")
        ):
            raise ValueError("max_position_weight must be in (0, 1]")
        if self.transaction_cost_bps < 0:
            raise ValueError("transaction_cost_bps must be >= 0")
        if self.transaction_cost_cap_usd is not None and self.transaction_cost_cap_usd < 0:
            raise ValueError("transaction_cost_cap_usd must be >= 0")
        if not (Decimal("0") <= self.dividend_tax_rate < Decimal("1")):
            raise ValueError("dividend_tax_rate must be in [0, 1)")
        if self.min_daily_value_usd < 0:
            raise ValueError("min_daily_value_usd must be >= 0")
        if self.min_risk_observations < 2:
            raise ValueError("min_risk_observations must be >= 2")

    @property
    def fee_rate(self) -> Decimal:
        return self.transaction_cost_bps / Decimal("10000")

    def fee_for(self, gross: Decimal) -> Decimal:
        """Transaction cost of one trade: value x rate, rounded UP to the cent, never above the cap."""
        from .money import ZERO, cents_up

        if not self.fee_rate:
            return ZERO
        fee = cents_up(gross * self.fee_rate)
        if self.transaction_cost_cap_usd is not None:
            fee = min(fee, self.transaction_cost_cap_usd)
        return fee

    def warnings(self) -> list[str]:
        out = []
        if self.initial_price_mode in FAIRNESS_WARNINGS:
            out.append(FAIRNESS_WARNINGS[self.initial_price_mode])
        if self.allow_historical_prices:
            out.append(
                "Historical-price mode is ON: orders may fill at closes that were already known "
                "at submission. Only use this for testing or explicit admin-approved cases."
            )
        return out
