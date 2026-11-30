"""Plain data records used by the engine. These mirror the future database tables."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum
from typing import Mapping, Optional
from zoneinfo import ZoneInfo

from .calendar import UTC


class SecurityKind(str, Enum):
    EQUITY = "EQUITY"
    ETF = "ETF"
    LEVERAGED_ETF = "LEVERAGED_ETF"
    FUND = "FUND"  # only if approved by admins


@dataclass(frozen=True)
class Exchange:
    mic: str  # ISO 10383 market identifier, e.g. XNYS
    name: str
    tz: str  # IANA time zone, e.g. America/New_York
    close_time: time  # regular-session close, local time
    early_closes: Mapping[date, time] = field(default_factory=dict)

    def close_datetime(self, d: date) -> datetime:
        """UTC moment of the official close on local trading date d (handles DST)."""
        t = self.early_closes.get(d, self.close_time)
        return datetime.combine(d, t, tzinfo=ZoneInfo(self.tz)).astimezone(UTC)


@dataclass(frozen=True)
class Security:
    id: str  # internal unique id, e.g. "XKRX:005930"
    symbol: str  # provider symbol, e.g. "005930.KS"
    mic: str
    currency: str  # ISO 4217 trading currency
    name: str
    kind: SecurityKind
    eligible: bool = True
    # average daily traded value in USD over ~3 months (catalog snapshot); None = no figure (then allowed)
    avg_daily_value_usd: Optional[Decimal] = None


@dataclass(frozen=True)
class PriceBar:
    security_id: str
    date: date  # local trading date on the exchange
    close: Decimal  # official regular-session close, as traded (not dividend-adjusted)
    adj_close: Optional[Decimal] = None  # provider's dividend-adjusted close (cross-check only)
    source: str = "UNKNOWN"
    fetched_at: Optional[datetime] = None


@dataclass(frozen=True)
class FxRate:
    currency: str
    date: date
    usd_per_unit: Decimal  # convention: how many USD one unit of `currency` is worth
    source: str = "UNKNOWN"


@dataclass(frozen=True)
class RiskFreeRate:
    date: date
    annual_rate: Decimal  # e.g. 0.0525 for 5.25 %
    source: str = "UNKNOWN"


class ActionKind(str, Enum):
    SPLIT = "SPLIT"
    DIVIDEND = "DIVIDEND"


@dataclass(frozen=True)
class CorporateAction:
    id: str
    security_id: str
    kind: ActionKind
    ex_date: date
    amount: Optional[Decimal] = None  # dividend per share, in `currency`
    currency: Optional[str] = None
    ratio: Optional[Decimal] = None  # split: new shares per old share (2-for-1 -> 2)
    source: str = "UNKNOWN"


class DividendMode(str, Enum):
    REINVEST = "REINVEST"  # default: new shares of the same security at the ex-date close
    CASH = "CASH"  # paid into the USD cash balance


class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderKind(str, Enum):
    INITIAL = "INITIAL"  # launch portfolio
    WINDOW = "WINDOW"  # monthly trading window
    CONTINUOUS = "CONTINUOUS"  # any time during the competition, fills at the next close


class OrderStatus(str, Enum):
    PENDING = "PENDING"  # received, not yet validated (transient)
    ACCEPTED = "ACCEPTED"  # passed all checks, waiting for its execution price
    EXECUTED = "EXECUTED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


@dataclass
class Order:
    id: str
    participant_id: str
    security_id: str
    side: OrderSide
    kind: OrderKind
    submitted_at: datetime  # server timestamp, UTC
    window_id: Optional[str] = None
    amount_usd: Optional[Decimal] = None  # BUY: USD to invest
    quantity: Optional[Decimal] = None  # SELL: shares to sell
    sell_all: bool = False
    idempotency_key: Optional[str] = None
    status: OrderStatus = OrderStatus.PENDING
    reason: Optional[str] = None
    seq: int = 0  # submission sequence number, deterministic tie-break


@dataclass(frozen=True)
class TradingWindow:
    id: str
    opens_at: datetime  # UTC
    closes_at: datetime  # UTC
    designated_date: Optional[date] = None  # used by DESIGNATED_DAY_CLOSE mode

    def is_open(self, now: datetime) -> bool:
        return self.opens_at <= now < self.closes_at


@dataclass(frozen=True)
class Execution:
    order_id: str
    participant_id: str
    security_id: str
    side: OrderSide
    fill_date: date
    fill_at: datetime
    quantity: Decimal
    price_local: Decimal
    currency: str
    fx_usd_per_unit: Decimal
    gross_usd: Decimal
    fee_usd: Decimal
    price_source: str
    fx_source: str
    note: str = ""


@dataclass(frozen=True)
class DataException:
    kind: str  # MISSING_PRICE, STALE_PRICE, MISSING_FX, NO_FILL_PRICE, ADJ_MISMATCH, ...
    message: str
    security_id: Optional[str] = None
    date: Optional[date] = None
    participant_id: Optional[str] = None
