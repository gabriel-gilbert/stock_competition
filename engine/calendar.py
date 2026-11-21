"""Calendar conventions.

- All stored timestamps are timezone-aware UTC.
- Display time zone is Asia/Shanghai (Beijing time).
- A "global trading day" is Monday-Friday. Every participant gets exactly one NAV
  observation per global trading day, so annualising with sqrt(252) is consistent.
- Exchange-specific holidays are handled in market data: if an exchange is closed,
  the last available close is carried forward (and flagged).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

UTC = timezone.utc
SHANGHAI = ZoneInfo("Asia/Shanghai")


def require_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise ValueError("Timestamps must be timezone-aware (got naive %r)" % dt)
    return dt.astimezone(UTC)


def to_beijing(dt: datetime) -> datetime:
    return require_utc(dt).astimezone(SHANGHAI)


def is_global_trading_day(d: date) -> bool:
    return d.weekday() < 5


def global_trading_days(start: date, end: date) -> list[date]:
    """Inclusive list of Mon-Fri dates between start and end."""
    out = []
    d = start
    while d <= end:
        if is_global_trading_day(d):
            out.append(d)
        d += timedelta(days=1)
    return out


def previous_friday(d: date) -> date:
    """The Friday strictly before date d."""
    delta = (d.weekday() - 4) % 7 or 7
    return d - timedelta(days=delta)


def trading_days_between(earlier: date, later: date) -> int:
    """Number of global trading days in (earlier, later]. 0 if same day."""
    if later <= earlier:
        return 0
    return len(global_trading_days(earlier + timedelta(days=1), later))
