"""Demo competition on SYNTHETIC data (not real prices). Run:  python -m engine.demo"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

from .calendar import SHANGHAI, UTC, global_trading_days
from .competition import Competition
from .models import OrderSide, TradingWindow
from .orders import OrderRequest
from .providers.synthetic import build_synthetic_market
from .settings import CompetitionSettings

LAUNCH = date(2026, 1, 5)  # Monday
END = date(2026, 4, 30)
D = Decimal


def bj(y, m, d, h=0, mi=0) -> datetime:
    """A Beijing-time moment, converted to UTC."""
    return datetime(y, m, d, h, mi, tzinfo=SHANGHAI).astimezone(UTC)


def build_demo() -> Competition:
    market = build_synthetic_market(date(2025, 12, 29), END)
    settings = CompetitionSettings(
        launch_date=LAUNCH,
        initial_deadline=bj(2026, 1, 5, 7, 0),  # before the first Asian market opens on Monday
        end_date=END,
        min_risk_observations=63,
    )
    windows = [
        TradingWindow("2026-02", bj(2026, 2, 2, 0, 0), bj(2026, 2, 3, 8, 0), date(2026, 2, 2)),
        TradingWindow("2026-03", bj(2026, 3, 2, 0, 0), bj(2026, 3, 3, 8, 0), date(2026, 3, 2)),
        TradingWindow("2026-04", bj(2026, 4, 6, 0, 0), bj(2026, 4, 7, 8, 0), date(2026, 4, 6)),
    ]
    comp = Competition(settings, market, windows, benchmark_security_id="SYN:SPY")
    for pid, name in [("alice", "Alice"), ("ben", "Ben"), ("chen", "Chen"), ("divya", "Divya")]:
        comp.register_participant(pid, name)

    t0 = bj(2026, 1, 3, 20, 0)  # Saturday evening
    comp.submit_initial_portfolio("alice", [("SYN:AAPL", D("0.3")), ("SYN:NVDA", D("0.3")), ("SYN:MSFT", D("0.3"))], t0)
    comp.submit_initial_portfolio("ben", [("SYN:SPY", D("0.4")), ("SYN:VEA", D("0.3")), ("SYN:VWO", D("0.2")), ("SYN:BND", D("0.1"))], t0)
    comp.submit_initial_portfolio("chen", [("SYN:000660", D("0.3")), ("SYN:005930", D("0.3")), ("SYN:2330", D("0.3")), ("SYN:7203", D("0.1"))], t0)
    comp.submit_initial_portfolio("divya", [("SYN:SSO", D("0.4")), ("SYN:TQQQ", D("0.3"))], t0)
    return comp


def run_demo(verbose: bool = True) -> Competition:
    comp = build_demo()
    trades_done = set()
    for d in global_trading_days(date(2026, 1, 2), END):
        now = datetime.combine(d + timedelta(days=1), datetime.min.time(), tzinfo=SHANGHAI).replace(hour=8, minute=30).astimezone(UTC)
        if d == date(2026, 2, 2) and "feb" not in trades_done:
            t = bj(2026, 2, 2, 1, 0)
            comp.submit_order("alice", OrderRequest("SYN:MSFT", OrderSide.SELL, sell_all=True), t)
            comp.submit_order("alice", OrderRequest("SYN:SPY", OrderSide.BUY, amount_usd=D("250000")), t + timedelta(minutes=5))
            comp.submit_order("chen", OrderRequest("SYN:2330", OrderSide.SELL, sell_all=True), t)
            comp.submit_order("chen", OrderRequest("SYN:MC", OrderSide.BUY, amount_usd=D("280000")), t + timedelta(minutes=1))
            comp.submit_order("divya", OrderRequest("SYN:BND", OrderSide.BUY, amount_usd=D("200000")), t)
            trades_done.add("feb")
        result = comp.run_daily(d, now)
    if verbose:
        print("DEMO COMPETITION - SYNTHETIC DATA, NOT REAL PRICES")
        print(f"As of {END}\n")
        print(f"{'#':>2} {'Name':<8} {'NAV (USD)':>16} {'Return':>8} {'Vol':>7} {'Sharpe':>7} {'Score':>8} {'RA#':>4} {'Comb#':>5} {'Hold':>4}")
        for r in result.leaderboard:
            fmt = lambda x, p="{:.2%}": "n/a" if x is None else p.format(x)
            print(f"{r.rank_return:>2} {r.name:<8} {r.nav:>16,.2f} {fmt(r.total_return):>8} {fmt(r.annual_volatility, '{:.1%}'):>7} "
                  f"{fmt(r.sharpe, '{:.2f}'):>7} {fmt(r.risk_adjusted_score):>8} {str(r.rank_risk_adjusted or '-'):>4} "
                  f"{str(r.rank_combined or '-'):>5} {r.holdings_count:>4}")
        if result.benchmark:
            b = result.benchmark
            print(f"\nBenchmark (S&P 500 ETF): return {b.cumulative_return:.2%}, vol {b.annual_volatility:.1%}")
        for w in comp.settings.warnings():
            print(f"\nWARNING: {w}")
    return comp


if __name__ == "__main__":
    run_demo()
