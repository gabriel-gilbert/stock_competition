"""Daily portfolio valuation (NAV) in USD.

Convention: valuation date D is a global trading day (Mon-Fri). Each holding is valued at its
latest official close dated on or before D, converted with the latest FX rate on or before D.
If a price is older than D because the exchange was closed (holiday) it is "carried forward".
If it is older for any other reason, or data for D has not been downloaded yet, the snapshot
is PROVISIONAL and the problem is listed. A snapshot with no problems is FINAL.

NAV = USD value of all holdings + USD cash.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Optional

from .calendar import trading_days_between
from .ledger import Ledger, PortfolioState
from .marketdata import MarketData
from .models import DataException
from .money import ZERO, nav_round


@dataclass(frozen=True)
class HoldingValue:
    security_id: str
    shares: Decimal
    price_local: Optional[Decimal]
    price_date: Optional[date]
    currency: str
    fx_usd_per_unit: Optional[Decimal]
    fx_date: Optional[date]
    value_usd: Decimal
    price_source: str = ""


@dataclass
class ValuedState:
    nav: Decimal
    cash: Decimal
    securities_value: Decimal
    holdings: list[HoldingValue]
    problems: list[DataException] = field(default_factory=list)


@dataclass
class NavSnapshot:
    participant_id: str
    date: date
    nav: Decimal
    cash: Decimal
    securities_value: Decimal
    holdings: list[HoldingValue]
    status: str  # "FINAL" | "PROVISIONAL"
    problems: list[DataException] = field(default_factory=list)

    @property
    def holdings_count(self) -> int:
        return sum(1 for h in self.holdings if h.shares > 0)


def value_state(
    state: PortfolioState,
    market: MarketData,
    d: date,
    max_stale_days: int = 5,
    participant_id: Optional[str] = None,
) -> ValuedState:
    holdings: list[HoldingValue] = []
    problems: list[DataException] = []
    total = ZERO
    for sec_id in sorted(state.positions):
        shares = state.positions[sec_id]
        sec = market.security(sec_id)
        bar = market.latest_close(sec_id, d)
        fx = market.fx_rate(sec.currency, d)
        if bar is None or fx is None:
            # Should never happen for an executed position; flag loudly, never guess.
            problems.append(DataException("MISSING_PRICE" if bar is None else "MISSING_FX",
                                          f"No {'price' if bar is None else 'FX'} for {sec_id} on/before {d}",
                                          sec_id, d, participant_id))
            holdings.append(HoldingValue(sec_id, shares, None, None, sec.currency, None, None, ZERO))
            continue
        if bar.date < d:
            through = market.fetched_through.get(sec_id)
            closed_days = all(
                market.is_holiday(sec.mic, x)
                for x in _days_after(bar.date, d)
            )
            if through is None or through < d:
                problems.append(DataException("DATA_NOT_YET_AVAILABLE",
                                              f"{sec_id}: data only through {through}", sec_id, d, participant_id))
            elif not closed_days:
                problems.append(DataException("MISSING_PRICE",
                                              f"{sec_id}: no close on {d}, using {bar.date}", sec_id, d, participant_id))
            if trading_days_between(bar.date, d) > max_stale_days:
                problems.append(DataException("STALE_PRICE",
                                              f"{sec_id}: last close {bar.date} older than {max_stale_days} trading days",
                                              sec_id, d, participant_id))
        if trading_days_between(fx.date, d) > max_stale_days:
            problems.append(DataException("STALE_FX", f"{sec.currency}: last rate {fx.date}", sec_id, d, participant_id))
        value = shares * bar.close * fx.usd_per_unit
        total += value
        holdings.append(HoldingValue(sec_id, shares, bar.close, bar.date, sec.currency,
                                     fx.usd_per_unit, fx.date, nav_round(value), bar.source))
    return ValuedState(nav_round(total + state.cash_usd), state.cash_usd, nav_round(total), holdings, problems)


def value_portfolio(
    ledger: Ledger, participant_id: str, market: MarketData, d: date, max_stale_days: int = 5
) -> NavSnapshot:
    state = ledger.state(participant_id, through_date=d)
    v = value_state(state, market, d, max_stale_days, participant_id)
    status = "FINAL" if not v.problems else "PROVISIONAL"
    return NavSnapshot(participant_id, d, v.nav, v.cash, v.securities_value, v.holdings, status, v.problems)


def _days_after(start: date, end: date):
    from .calendar import global_trading_days
    from datetime import timedelta

    return global_trading_days(start + timedelta(days=1), end)
