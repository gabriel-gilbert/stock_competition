"""Exchange trading calendars (holidays and early closes) from the free `exchange_calendars` library.

Used to tell a holiday (no close expected: last price carried forward, snapshot stays FINAL)
apart from missing data (a close was expected: orders wait, admins are alerted), and to know
early-close days (an order placed after an early close must not get that day's known price).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

# Our MIC -> calendar name in exchange_calendars (ETF venues trade on the NYSE calendar)
CALENDAR_FOR_MIC = {
    "XNYS": "XNYS", "XNAS": "XNAS", "ARCX": "XNYS", "BATS": "XNYS",
    "XKRX": "XKRX", "XKOS": "XKRX", "XTAI": "XTAI", "XTKS": "XTKS", "XHKG": "XHKG",
    "XSHG": "XSHG", "XSHE": "XSHG", "XPAR": "XPAR", "XAMS": "XAMS", "XETR": "XETR",
    "XLON": "XLON", "XSWX": "XSWX", "XASX": "XASX",
}


@dataclass
class CalendarInfo:
    sessions: set[date]
    holidays: set[date]  # weekdays with no session
    early_closes: dict[date, time]  # local close time on days closing earlier than normal
    known: bool = True  # False when no calendar exists: every weekday is assumed to be a session


def calendar_info(mic: str, tz: str, regular_close: time, start: date, end: date) -> CalendarInfo:
    name = CALENDAR_FOR_MIC.get(mic)
    weekdays = {start + timedelta(days=i) for i in range((end - start).days + 1)
                if (start + timedelta(days=i)).weekday() < 5}
    if name is None:
        return CalendarInfo(weekdays, set(), {}, known=False)
    import exchange_calendars as xc
    import pandas as pd

    cal = xc.get_calendar(name)
    lo, hi = max(start, cal.first_session.date()), min(end, cal.last_session.date())
    if lo > hi:
        return CalendarInfo(weekdays, set(), {}, known=False)
    sessions_idx = cal.sessions_in_range(pd.Timestamp(lo), pd.Timestamp(hi))
    sessions = {s.date() for s in sessions_idx}
    zone = ZoneInfo(tz)
    early = {}
    for s in sessions_idx:
        local_close = cal.session_close(s).tz_convert(zone).time()
        if local_close < regular_close:
            early[s.date()] = local_close
    holidays = {d for d in weekdays if lo <= d <= hi and d not in sessions}
    return CalendarInfo(sessions, holidays, early)


def fetched_through(sessions: CalendarInfo, have: set[date], start: date, today: date,
                    final: callable, previous: Optional[date]) -> Optional[date]:
    """Latest date D such that every expected session up to D has a final close in `have`.
    Walks forward from `start`; stops at the first expected session that is missing, or whose
    close is not final yet (`final(d)` is False)."""
    through = previous
    d = start
    while d <= today:
        expected = d in sessions.sessions if sessions.known else d.weekday() < 5
        if expected:
            if not final(d) or d not in have:
                break
        elif not final(d):  # a non-session day only counts once its would-be close has passed
            break
        through = d if through is None or d > through else through
        d += timedelta(days=1)
    return through
