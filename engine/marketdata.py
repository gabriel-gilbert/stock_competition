"""Read-only, in-memory view of stored market data (prices, FX, risk-free, corporate actions).

The engine never fetches or invents data. It only reads what providers stored. Any gap is
reported, never filled with a made-up number.
"""
from __future__ import annotations

import bisect
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Iterable, Optional
from zoneinfo import ZoneInfo

from .calendar import require_utc
from .models import CorporateAction, Exchange, FxRate, PriceBar, RiskFreeRate, Security

USD = "USD"
ECB_PUBLISHED = time(16, 0)  # ECB reference rates are published around 16:00 Frankfurt time


class MarketData:
    def __init__(
        self,
        exchanges: Iterable[Exchange],
        securities: Iterable[Security],
        prices: Iterable[PriceBar] = (),
        fx_rates: Iterable[FxRate] = (),
        risk_free: Iterable[RiskFreeRate] = (),
        actions: Iterable[CorporateAction] = (),
        fetched_through: Optional[dict[str, date]] = None,
        holidays: Optional[dict[str, set[date]]] = None,
        no_trade: Optional[dict[str, set[date]]] = None,
    ) -> None:
        self.exchanges = {e.mic: e for e in exchanges}
        self.securities = {s.id: s for s in securities}
        for s in self.securities.values():
            if s.mic not in self.exchanges:
                raise ValueError(f"Security {s.id} references unknown exchange {s.mic}")
        self._bars: dict[str, list[PriceBar]] = defaultdict(list)
        self._bar_dates: dict[str, list[date]] = defaultdict(list)
        self._fx: dict[str, list[FxRate]] = defaultdict(list)
        self._fx_dates: dict[str, list[date]] = defaultdict(list)
        self._rf: list[RiskFreeRate] = []
        self._rf_dates: list[date] = []
        self._actions: dict[str, list[CorporateAction]] = defaultdict(list)
        # Last date for which the provider has delivered complete data, per security.
        self.fetched_through: dict[str, date] = dict(fetched_through or {})
        self.holidays: dict[str, set[date]] = {k: set(v) for k, v in (holidays or {}).items()}
        # accepted gaps for one security (suspension / provider never delivered a close)
        self.no_trade: dict[str, set[date]] = {k: set(v) for k, v in (no_trade or {}).items()}
        for b in prices:
            self.add_price(b)
        for r in fx_rates:
            self.add_fx(r)
        for r in risk_free:
            self.add_risk_free(r)
        for a in actions:
            self.add_action(a)

    # ---- loading -------------------------------------------------------------------------
    def add_price(self, bar: PriceBar) -> None:
        if bar.security_id not in self.securities:
            raise ValueError(f"Price for unknown security {bar.security_id}")
        if bar.close <= 0:
            raise ValueError(f"Non-positive close for {bar.security_id} on {bar.date}")
        dates = self._bar_dates[bar.security_id]
        i = bisect.bisect_left(dates, bar.date)
        if i < len(dates) and dates[i] == bar.date:
            self._bars[bar.security_id][i] = bar  # corrected price replaces the old one
        else:
            dates.insert(i, bar.date)
            self._bars[bar.security_id].insert(i, bar)

    def add_fx(self, rate: FxRate) -> None:
        if rate.usd_per_unit <= 0:
            raise ValueError(f"Non-positive FX rate for {rate.currency} on {rate.date}")
        dates = self._fx_dates[rate.currency]
        i = bisect.bisect_left(dates, rate.date)
        if i < len(dates) and dates[i] == rate.date:
            self._fx[rate.currency][i] = rate
        else:
            dates.insert(i, rate.date)
            self._fx[rate.currency].insert(i, rate)

    def add_risk_free(self, rate: RiskFreeRate) -> None:
        i = bisect.bisect_left(self._rf_dates, rate.date)
        if i < len(self._rf_dates) and self._rf_dates[i] == rate.date:
            self._rf[i] = rate
        else:
            self._rf_dates.insert(i, rate.date)
            self._rf.insert(i, rate)

    def add_action(self, action: CorporateAction) -> None:
        lst = self._actions[action.security_id]
        if any(a.id == action.id for a in lst):
            return
        lst.append(action)
        lst.sort(key=lambda a: (a.ex_date, 0 if a.kind.value == "SPLIT" else 1, a.id))

    # ---- queries -------------------------------------------------------------------------
    def security(self, security_id: str) -> Security:
        return self.securities[security_id]

    def exchange_of(self, security_id: str) -> Exchange:
        return self.exchanges[self.securities[security_id].mic]

    def bars(self, security_id: str) -> list[PriceBar]:
        return list(self._bars.get(security_id, []))

    def close_on(self, security_id: str, d: date) -> Optional[PriceBar]:
        dates = self._bar_dates.get(security_id, [])
        i = bisect.bisect_left(dates, d)
        if i < len(dates) and dates[i] == d:
            return self._bars[security_id][i]
        return None

    def latest_close(self, security_id: str, d: date) -> Optional[PriceBar]:
        """Latest bar dated on or before d."""
        dates = self._bar_dates.get(security_id, [])
        i = bisect.bisect_right(dates, d)
        return self._bars[security_id][i - 1] if i else None

    def first_bar_after(
        self, security_id: str, after: datetime, min_date: Optional[date] = None
    ) -> Optional[PriceBar]:
        """First bar whose official close happened strictly after `after` (UTC).

        Only bars up to `fetched_through` are considered, so an order never skips a close
        that simply has not been downloaded yet.
        """
        after = require_utc(after)
        ex = self.exchange_of(security_id)
        through = self.fetched_through.get(security_id)
        for bar in self._bars.get(security_id, []):
            if through is not None and bar.date > through:
                return None
            if min_date is not None and bar.date < min_date:
                continue
            if ex.close_datetime(bar.date) > after:
                return bar
        return None

    def next_close(self, mic: str, after: datetime) -> datetime:
        """The first official close of exchange `mic` strictly after `after` (UTC): skips weekends,
        holidays and early closes are respected. Used for "orders fill at the next close"."""
        after = require_utc(after)
        ex = self.exchanges[mic]
        d = after.astimezone(ZoneInfo(ex.tz)).date()
        for _ in range(40):
            if d.weekday() < 5 and not self.is_holiday(mic, d) and ex.close_datetime(d) > after:
                return ex.close_datetime(d)
            d += timedelta(days=1)
        raise ValueError(f"no close found for {mic} after {after}")

    def is_holiday(self, mic: str, d: date) -> bool:
        return d in self.holidays.get(mic, set())

    def is_closed(self, security_id: str, d: date) -> bool:
        """No close is expected for this security on d (exchange holiday or accepted gap)."""
        return self.is_holiday(self.securities[security_id].mic, d) or d in self.no_trade.get(security_id, set())

    def fx_rate(self, currency: str, d: date) -> Optional[FxRate]:
        """Latest FX rate dated on or before d. USD is always exactly 1."""
        if currency == USD:
            return FxRate(USD, d, Decimal("1"), "IDENTITY")
        dates = self._fx_dates.get(currency, [])
        i = bisect.bisect_right(dates, d)
        return self._fx[currency][i - 1] if i else None

    def fx_known_at(self, currency: str, moment: datetime) -> Optional[FxRate]:
        """The latest FX rate already PUBLISHED at `moment`. ECB reference rates appear around
        16:00 Frankfurt time, so before that the previous business day's rate is the latest known.
        Used for continuous trading: a trade converts at the rate known at its close, which makes the
        result the same whether the job runs an hour after the close or the next morning."""
        local = require_utc(moment).astimezone(ZoneInfo("Europe/Berlin"))
        known_through = local.date() if local.time() >= ECB_PUBLISHED else local.date() - timedelta(days=1)
        return self.fx_rate(currency, known_through)

    def risk_free(self, d: date) -> Optional[RiskFreeRate]:
        i = bisect.bisect_right(self._rf_dates, d)
        return self._rf[i - 1] if i else None

    def actions_for(self, security_id: str) -> list[CorporateAction]:
        return list(self._actions.get(security_id, []))
