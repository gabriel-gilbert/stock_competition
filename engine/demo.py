"""Demo competition on SYNTHETIC data (not real prices). Run:  python -m engine.demo

The scenario (who buys what, when) is plain data below, so the database seed
(engine/db/seed_demo.py) replays exactly the same events and must reach the same results.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from .calendar import SHANGHAI, UTC, global_trading_days
from .competition import Competition
from .models import OrderSide, TradingWindow
from .orders import OrderRequest
from .providers.synthetic import build_synthetic_market
from .settings import CompetitionSettings

D = Decimal
LAUNCH = date(2026, 1, 5)  # Monday
END = date(2026, 4, 30)
DATA_START = date(2025, 12, 29)
BENCHMARK_SECURITY = "SYN:SPY"


def bj(y, m, d, h=0, mi=0) -> datetime:
    """A Beijing-time moment, converted to UTC."""
    return datetime(y, m, d, h, mi, tzinfo=SHANGHAI).astimezone(UTC)


INITIAL_DEADLINE = bj(2026, 1, 5, 7, 0)  # before the first Asian market opens on Monday
INITIAL_SUBMITTED_AT = bj(2026, 1, 3, 20, 0)  # Saturday evening
PARTICIPANTS = [("alice", "Alice"), ("ben", "Ben"), ("chen", "Chen"), ("divya", "Divya")]
INITIAL_ALLOCATIONS = {
    "alice": [("SYN:AAPL", D("0.3")), ("SYN:NVDA", D("0.3")), ("SYN:MSFT", D("0.3"))],
    "ben": [("SYN:SPY", D("0.4")), ("SYN:VEA", D("0.3")), ("SYN:VWO", D("0.2")), ("SYN:BND", D("0.1"))],
    "chen": [("SYN:000660", D("0.3")), ("SYN:005930", D("0.3")), ("SYN:2330", D("0.3")), ("SYN:7203", D("0.1"))],
    "divya": [("SYN:SSO", D("0.4")), ("SYN:TQQQ", D("0.3"))],
}
WINDOWS = [
    TradingWindow("2026-02", bj(2026, 2, 2, 0, 0), bj(2026, 2, 3, 8, 0), date(2026, 2, 2)),
    TradingWindow("2026-03", bj(2026, 3, 2, 0, 0), bj(2026, 3, 3, 8, 0), date(2026, 3, 2)),
    TradingWindow("2026-04", bj(2026, 4, 6, 0, 0), bj(2026, 4, 7, 8, 0), date(2026, 4, 6)),
]
_T = bj(2026, 2, 2, 1, 0)
# (submitted_at, participant, request) - submitted after the daily job of the previous trading day
WINDOW_ORDERS = [
    (_T, "alice", OrderRequest("SYN:MSFT", OrderSide.SELL, sell_all=True)),
    (_T, "chen", OrderRequest("SYN:2330", OrderSide.SELL, sell_all=True)),
    (_T, "divya", OrderRequest("SYN:BND", OrderSide.BUY, amount_usd=D("200000"))),
    (_T + timedelta(minutes=1), "chen", OrderRequest("SYN:MC", OrderSide.BUY, amount_usd=D("280000"))),
    (_T + timedelta(minutes=5), "alice", OrderRequest("SYN:SPY", OrderSide.BUY, amount_usd=D("250000"))),
    # deliberately invalid: Ben tries to sell a stock he does not own (short sale) -> REJECTED
    (_T + timedelta(minutes=7), "ben", OrderRequest("SYN:TQQQ", OrderSide.SELL, quantity=D("100"))),
]


def demo_settings() -> CompetitionSettings:
    return CompetitionSettings(launch_date=LAUNCH, initial_deadline=INITIAL_DEADLINE, end_date=END,
                               min_risk_observations=63)


def job_time(d: date) -> datetime:
    """The daily job for trading day d runs at 08:30 Beijing time the next calendar day."""
    return datetime.combine(d + timedelta(days=1), time(8, 30), tzinfo=SHANGHAI).astimezone(UTC)


def demo_days() -> list[date]:
    return global_trading_days(date(2026, 1, 2), END)


def build_demo() -> Competition:
    market = build_synthetic_market(DATA_START, END)
    comp = Competition(demo_settings(), market, list(WINDOWS), benchmark_security_id=BENCHMARK_SECURITY)
    for pid, name in PARTICIPANTS:
        comp.register_participant(pid, name)
    for pid, alloc in INITIAL_ALLOCATIONS.items():
        comp.submit_initial_portfolio(pid, alloc, INITIAL_SUBMITTED_AT)
    return comp


def run_demo(verbose: bool = True) -> Competition:
    comp = build_demo()
    pending = sorted(WINDOW_ORDERS, key=lambda x: x[0])
    result = None
    for d in demo_days():
        now = job_time(d)
        result = comp.run_daily(d, now)
        # orders submitted between this job and the next one
        nxt = job_time(d + timedelta(days=3 if d.weekday() == 4 else 1))
        while pending and pending[0][0] < nxt:
            t, pid, req = pending.pop(0)
            comp.submit_order(pid, req, t)
    if verbose:
        print_leaderboard(comp, result)
    return comp


def print_leaderboard(comp: Competition, result) -> None:
    print("DEMO COMPETITION - SYNTHETIC DATA, NOT REAL PRICES")
    print(f"As of {result.date}\n")
    print(f"{'#':>2} {'Name':<8} {'NAV (USD)':>16} {'Return':>8} {'Vol':>7} {'Sharpe':>7} {'Score':>8} {'RA#':>4} {'Comb#':>5} {'Hold':>4}")
    fmt = lambda x, p="{:.2%}": "n/a" if x is None else p.format(x)
    for r in result.leaderboard:
        print(f"{r.rank_return:>2} {r.name:<8} {r.nav:>16,.2f} {fmt(r.total_return):>8} {fmt(r.annual_volatility, '{:.1%}'):>7} "
              f"{fmt(r.sharpe, '{:.2f}'):>7} {fmt(r.risk_adjusted_score):>8} {str(r.rank_risk_adjusted or '-'):>4} "
              f"{str(r.rank_combined or '-'):>5} {r.holdings_count:>4}")
    if result.benchmark:
        b = result.benchmark
        print(f"\nBenchmark (S&P 500 ETF): return {b.cumulative_return:.2%}, vol {b.annual_volatility:.1%}")
    for w in comp.settings.warnings():
        print(f"\nWARNING: {w}")


if __name__ == "__main__":
    run_demo()
