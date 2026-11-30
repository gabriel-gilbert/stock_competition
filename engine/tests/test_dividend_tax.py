"""Dividend tax (15% by default, everyone) and the per-stock choice REINVEST / CASH (decided 2026-11-30).

Scenario: p1 holds 10,000 AAA (bought at 100). Dividend USD 2 per share, ex-date Tue 10 Feb, AAA closes 98.
Gross 20,000; tax 15% = 3,000; net 17,000.
"""
from datetime import date

import pytest

from engine.ledger import EntryKind
from engine.models import DividendMode, OrderKind, OrderSide
from engine.orders import OrderRequest

from .helpers import FEB2, IN_WINDOW, SAT, D, flat_market, make_comp, make_settings, run, run_through, utc
from .test_corporate_actions_fx import FEB9, FEB10, FEB11, div

EX_CLOSE = utc(2026, 2, 10, 21, 0)  # New York close on the ex-date (winter time)
CASH, REINVEST = DividendMode.CASH, DividendMode.REINVEST


def market():
    return flat_market(overrides={"US:AAA": {FEB10: "98", FEB11: "99"}}, actions=[div("US:AAA", FEB10, "2")])


def started(m=None, alloc=(("US:AAA", "1"),), **kw):
    c = make_comp(m or market(), participants=("p1",), **kw)
    c.submit_initial_portfolio("p1", [(s, D(w)) for s, w in alloc], SAT)
    return c


def kinds(c, pid="p1"):
    return [e.kind for e in c.ledger.entries_for(pid) if e.kind.name.startswith("DIVIDEND")]


def test_default_is_15_percent_tax_and_reinvest():
    assert make_settings().dividend_tax_rate == D("0.15")
    c = started()
    run_through(c, FEB11)
    assert kinds(c) == [EntryKind.DIVIDEND_REINVEST]
    # net 17,000 USD / 98 = 173.46938775 new shares (rounded down)
    assert c.ledger.state("p1").shares("US:AAA") == D("10000") + D("173.46938775")
    nav9, nav10 = c.snapshots[("p1", FEB9)].nav, c.snapshots[("p1", FEB10)].nav
    assert abs((nav9 - nav10) - D("3000")) < D("0.01")  # the ex-date shows exactly the tax as a loss
    note = next(e.note for e in c.ledger.entries_for("p1") if e.kind == EntryKind.DIVIDEND_REINVEST)
    assert "15% tax withheld" in note


def test_cash_choice_pays_85_percent_into_cash_and_keeps_the_shares():
    c = started()  # everything invested: cash 0
    c.set_dividend_choice("p1", "US:AAA", CASH, utc(2026, 2, 3, 2, 0))
    run_through(c, FEB11)
    assert kinds(c) == [EntryKind.DIVIDEND_CASH]
    st = c.ledger.state("p1")
    assert st.shares("US:AAA") == D("10000")
    assert st.cash_usd == D("17000.00")


def test_the_choice_must_be_made_before_the_ex_date_close():
    for at, expected in [(utc(2026, 2, 10, 20, 59), EntryKind.DIVIDEND_CASH),   # one minute before: counts
                         (EX_CLOSE, EntryKind.DIVIDEND_REINVEST),                # at the close: too late
                         (utc(2026, 2, 11, 3, 0), EntryKind.DIVIDEND_REINVEST)]:  # after: too late
        c = started()
        c.set_dividend_choice("p1", "US:AAA", CASH, at)
        run_through(c, FEB11)
        assert kinds(c) == [expected], at


def test_the_last_choice_before_the_close_counts():
    c = started()
    c.set_dividend_choice("p1", "US:AAA", CASH, utc(2026, 2, 3))
    c.set_dividend_choice("p1", "US:AAA", REINVEST, utc(2026, 2, 6))
    c.set_dividend_choice("p1", "US:AAA", CASH, utc(2026, 2, 12))  # after: for the next dividend
    run_through(c, FEB11)
    assert kinds(c) == [EntryKind.DIVIDEND_REINVEST]


def test_the_choice_is_per_stock():
    m = flat_market(actions=[div("US:AAA", FEB10, "2"), div("US:BBB", FEB10, "1")])
    c = started(m, alloc=(("US:AAA", "0.5"), ("US:BBB", "0.5")))
    c.set_dividend_choice("p1", "US:BBB", CASH, utc(2026, 2, 3))
    run_through(c, FEB11)
    by_sec = {e.security_id: e.kind for e in c.ledger.entries_for("p1") if e.kind.name.startswith("DIVIDEND")}
    assert by_sec == {"US:AAA": EntryKind.DIVIDEND_REINVEST, "US:BBB": EntryKind.DIVIDEND_CASH}


def test_cash_dividend_is_paid_once_even_if_the_job_reruns():
    c = started()
    c.set_dividend_choice("p1", "US:AAA", CASH, utc(2026, 2, 3))
    run_through(c, FEB11)
    cash = c.ledger.state("p1").cash_usd
    run_through(c, FEB11)
    run_through(c, FEB11, start=FEB10)
    assert kinds(c) == [EntryKind.DIVIDEND_CASH] and c.ledger.state("p1").cash_usd == cash


def test_sold_everything_at_the_ex_date_close_gets_taxed_cash_even_if_reinvest_was_chosen():
    # same scenario as test_entitlement_buyer_on_ex_date_gets_nothing_seller_gets_cash, with the 15% tax
    m = flat_market(overrides={"US:BBB": {FEB2: "97"}}, actions=[div("US:BBB", FEB2, "3")])
    c = make_comp(m, participants=("seller",))
    c.submit_initial_portfolio("seller", [("US:BBB", D("0.5"))], SAT)
    run_through(c, date(2026, 1, 30))
    c.submit_order("seller", OrderRequest("US:BBB", OrderSide.SELL, sell_all=True), IN_WINDOW)
    run(c, FEB2)
    s = c.ledger.state("seller")
    assert s.shares("US:BBB") == 0 and s.holdings_count == 0  # no position re-created
    assert s.cash_usd == D("500000") + D("5000") * 97 + D("12750")  # 5000 x 3 = 15,000 gross, 85% = 12,750


def test_zero_tax_gives_the_full_dividend():
    c = started(dividend_tax_rate=D("0"))
    c.set_dividend_choice("p1", "US:AAA", CASH, utc(2026, 2, 3))
    run_through(c, FEB11)
    assert c.ledger.state("p1").cash_usd == D("20000.00")


def test_benchmarks_pay_the_same_tax_and_always_reinvest():
    c = started()
    c._register("bench", "bench")  # noqa: SLF001 (what the database job restores)
    c.benchmark_ids.add("bench")
    c._submit("bench", OrderRequest("US:AAA", OrderSide.BUY, amount_usd=D("1000000")), OrderKind.INITIAL, SAT,  # noqa: SLF001
              actor="system")
    c.set_dividend_choice("bench", "US:AAA", CASH, utc(2026, 2, 3))  # ignored: benchmarks always reinvest
    run_through(c, FEB11)
    assert kinds(c, "bench") == [EntryKind.DIVIDEND_REINVEST]
    assert c.ledger.state("bench").shares("US:AAA") == c.ledger.state("p1").shares("US:AAA")  # same 15% tax


@pytest.mark.parametrize("bad", ["-0.01", "1", "1.5"])
def test_tax_rate_must_be_between_0_and_100_percent(bad):
    with pytest.raises(ValueError, match="dividend_tax_rate"):
        make_settings(dividend_tax_rate=D(bad))
