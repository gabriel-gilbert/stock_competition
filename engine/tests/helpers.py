"""Small hand-built SYNTHETIC markets for tests, so expected results can be computed by hand."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from engine.calendar import UTC, global_trading_days
from engine.competition import Competition
from engine.marketdata import MarketData
from engine.models import CorporateAction, FxRate, PriceBar, RiskFreeRate, Security, SecurityKind, TradingWindow
from engine.reference import EXCHANGES
from engine.settings import CompetitionSettings

D = Decimal
LAUNCH = date(2026, 1, 5)  # Monday
FRIDAY = date(2026, 1, 2)
SAT = datetime(2026, 1, 3, 12, 0, tzinfo=UTC)
DEADLINE = datetime(2026, 1, 4, 23, 0, tzinfo=UTC)  # Mon 07:00 Beijing, before Tokyo/Seoul open

# Window: Mon 2 Feb 00:00 Beijing -> Tue 3 Feb 08:00 Beijing
WINDOW = TradingWindow("w1", datetime(2026, 2, 1, 16, 0, tzinfo=UTC), datetime(2026, 2, 3, 0, 0, tzinfo=UTC),
                       date(2026, 2, 2))
IN_WINDOW = datetime(2026, 2, 1, 17, 0, tzinfo=UTC)  # Mon 01:00 Beijing: before every Monday close
FEB2, FEB3 = date(2026, 2, 2), date(2026, 2, 3)

SECURITIES = [
    Security("US:AAA", "AAA", "XNYS", "USD", "Alpha Corp", SecurityKind.EQUITY),
    Security("US:BBB", "BBB", "XNYS", "USD", "Beta Corp", SecurityKind.EQUITY),
    Security("JP:CCC", "CCC.T", "XTKS", "JPY", "Gamma KK", SecurityKind.EQUITY),
    Security("KR:DDD", "DDD.KS", "XKRX", "KRW", "Delta Co", SecurityKind.EQUITY),
    Security("US:ETF", "ETF", "ARCX", "USD", "Index ETF", SecurityKind.ETF),
    Security("US:LEV", "LEV", "ARCX", "USD", "3x ETF", SecurityKind.LEVERAGED_ETF),
    Security("US:FUT", "FUT", "XNYS", "USD", "Not allowed", SecurityKind.FUND),
    Security("US:OFF", "OFF", "XNYS", "USD", "Delisted", SecurityKind.EQUITY, eligible=False),
] + [Security(f"US:S{i}", f"S{i}", "XNYS", "USD", f"Stock {i}", SecurityKind.EQUITY) for i in range(1, 12)]


def utc(y, m, d, h=0, mi=0) -> datetime:
    return datetime(y, m, d, h, mi, tzinfo=UTC)


def days(start=date(2025, 12, 22), end=date(2026, 3, 31)) -> list[date]:
    return global_trading_days(start, end)


def flat_market(
    overrides: dict[str, dict[date, str]] | None = None,
    fx_overrides: dict[str, dict[date, str]] | None = None,
    actions: list[CorporateAction] = (),
    fetched_through: dict[str, date] | None = None,
    holidays: dict[str, set[date]] | None = None,
    drop: dict[str, set[date]] | None = None,
    end: date = date(2026, 3, 31),
) -> MarketData:
    """Every security trades at 100 (JPY 1000, KRW 10000) every weekday unless overridden.
    FX: JPY 0.0067, KRW 0.00075 USD per unit. Overrides are 'from this date on' step changes."""
    base = {"USD": "100", "JPY": "1000", "KRW": "10000"}
    overrides = overrides or {}
    drop = drop or {}
    prices = []
    for s in SECURITIES:
        level = D(base[s.currency])
        steps = sorted((overrides.get(s.id) or {}).items())
        for d in days(end=end):
            for sd, v in steps:
                if d >= sd:
                    level = D(v)
            if d in drop.get(s.id, set()) or d in (holidays or {}).get(s.mic, set()):
                continue
            prices.append(PriceBar(s.id, d, level, None, "SYNTHETIC"))
    fx_base = {"JPY": "0.0067", "KRW": "0.00075"}
    fx_overrides = fx_overrides or {}
    fx = []
    for ccy, r in fx_base.items():
        level = D(r)
        steps = sorted((fx_overrides.get(ccy) or {}).items())
        for d in days(end=end):
            for sd, v in steps:
                if d >= sd:
                    level = D(v)
            fx.append(FxRate(ccy, d, level, "SYNTHETIC"))
    return MarketData(
        exchanges=[EXCHANGES[m] for m in {s.mic for s in SECURITIES}],
        securities=SECURITIES,
        prices=prices,
        fx_rates=fx,
        risk_free=[RiskFreeRate(d, D("0.0504"), "SYNTHETIC") for d in days(end=end)],
        actions=actions,
        fetched_through=fetched_through if fetched_through is not None else {s.id: end for s in SECURITIES},
        holidays=holidays,
    )


def make_settings(**kw) -> CompetitionSettings:
    base = dict(launch_date=LAUNCH, initial_deadline=DEADLINE)
    base.update(kw)
    return CompetitionSettings(**base)


def make_comp(market: MarketData, windows=(WINDOW,), participants=("p1",), **settings_kw) -> Competition:
    comp = Competition(make_settings(**settings_kw), market, list(windows))
    for p in participants:
        comp.register_participant(p, p.upper())
    return comp


def run(comp: Competition, d: date):
    """Run the daily job for day d at 08:30 Beijing (00:30 UTC) on the next global trading day."""
    from datetime import time, timedelta

    nxt = d + timedelta(days=1)
    while nxt.weekday() >= 5:
        nxt += timedelta(days=1)
    return comp.run_daily(d, datetime.combine(nxt, time(0, 30), tzinfo=UTC))


def run_through(comp: Competition, end: date, start: date = FRIDAY):
    r = None
    for d in global_trading_days(start, end):
        r = run(comp, d)
    return r
