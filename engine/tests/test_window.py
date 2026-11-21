from datetime import date, timedelta

from engine.calendar import global_trading_days

import pytest

from engine.ledger import DuplicateEntryError, EntryKind, InvariantViolation, LedgerEntry
from engine.models import OrderSide, OrderStatus, TradingWindow
from engine.orders import OrderRequest
from engine.settings import WindowPriceMode

from .helpers import (FEB2, FEB3, FRIDAY, IN_WINDOW, SAT, WINDOW, D, flat_market, make_comp, run, run_through, utc)

BUY = lambda sid, amt, key=None: OrderRequest(sid, OrderSide.BUY, amount_usd=D(amt), idempotency_key=key)
SELL = lambda sid, qty=None, all_=False: OrderRequest(sid, OrderSide.SELL, quantity=None if qty is None else D(qty), sell_all=all_)


def started(market=None, alloc=(("US:AAA", "1"),), participants=("p1",), **kw):
    c = make_comp(market or flat_market(), participants=participants, **kw)
    for p in participants:
        c.submit_initial_portfolio(p, [(s, D(w)) for s, w in alloc], SAT)
    run_through(c, date(2026, 1, 30))
    return c


def test_orders_outside_window_are_rejected():
    c = started()
    for t in (utc(2026, 1, 20), utc(2026, 2, 1, 15, 59), WINDOW.closes_at, utc(2026, 2, 10)):
        o = c.submit_order("p1", SELL("US:AAA", "1"), t)
        assert o.status == OrderStatus.REJECTED and "WINDOW_CLOSED" in o.reason


def test_sell_then_reinvest_proceeds_same_window():
    m = flat_market(overrides={"US:AAA": {FEB2: "120"}, "US:BBB": {FEB2: "50"}})
    c = started(m)
    assert c.ledger.state("p1").shares("US:AAA") == D("10000")
    c.submit_order("p1", SELL("US:AAA", all_=True), IN_WINDOW)
    too_much = c.submit_order("p1", BUY("US:BBB", "1200000"), IN_WINDOW)
    assert "INSUFFICIENT_CASH" in too_much.reason  # estimate uses the last known close (100)
    b = c.submit_order("p1", BUY("US:BBB", "1000000"), IN_WINDOW)
    assert b.status == OrderStatus.ACCEPTED  # estimated sale proceeds count as available
    run(c, FEB2)
    s = c.ledger.state("p1")
    assert s.shares("US:AAA") == 0
    assert s.shares("US:BBB") == D("20000")  # 1,000,000 / 50, paid from the 1,200,000 proceeds
    assert s.cash_usd == D("200000")
    assert "reduced" not in (b.reason or "")


def test_buy_capped_at_available_cash_never_negative():
    c = started(flat_market(overrides={"US:AAA": {FEB2: "90"}}))
    c.submit_order("p1", SELL("US:AAA", all_=True), IN_WINDOW)
    b = c.submit_order("p1", BUY("US:BBB", "1000000"), IN_WINDOW)
    run(c, FEB2)
    s = c.ledger.state("p1")
    assert s.cash_usd >= 0
    assert s.shares("US:BBB") == D("9000")  # only 900,000 of proceeds available
    assert "reduced" in b.reason


def test_chronology_buy_filling_before_sale_cannot_use_its_proceeds():
    """Tokyo closes before New York. A Tokyo buy cannot be paid with a NY sale that happens later."""
    c = started()  # 100 % in US:AAA, ~0 cash
    c.submit_order("p1", SELL("US:AAA", all_=True), IN_WINDOW)
    b = c.submit_order("p1", BUY("JP:CCC", "500000"), IN_WINDOW)
    run(c, FEB2)
    assert b.status == OrderStatus.REJECTED and "INSUFFICIENT_CASH" in b.reason
    assert c.ledger.state("p1").cash_usd == D("1000000")


def test_partial_sale_and_multiple_trades():
    c = started(alloc=(("US:AAA", "0.5"), ("US:BBB", "0.5")))
    c.submit_order("p1", SELL("US:AAA", "1000"), IN_WINDOW)
    c.submit_order("p1", SELL("US:BBB", "500"), IN_WINDOW)
    c.submit_order("p1", BUY("US:ETF", "100000"), IN_WINDOW)
    c.submit_order("p1", BUY("US:LEV", "50000"), IN_WINDOW)
    r = run(c, FEB2)
    assert len(r.executions) == 4
    s = c.ledger.state("p1")
    assert (s.shares("US:AAA"), s.shares("US:BBB"), s.shares("US:ETF"), s.shares("US:LEV")) == (4000, 4500, 1000, 500)
    assert s.cash_usd == D("0")


def test_no_short_selling_or_overselling():
    c = started()
    assert "INSUFFICIENT_SHARES" in c.submit_order("p1", SELL("US:BBB", "1"), IN_WINDOW).reason
    assert "INSUFFICIENT_SHARES" in c.submit_order("p1", SELL("US:AAA", "10001"), IN_WINDOW).reason
    c.submit_order("p1", SELL("US:AAA", "6000"), IN_WINDOW)
    assert "INSUFFICIENT_SHARES" in c.submit_order("p1", SELL("US:AAA", "5000"), IN_WINDOW).reason


def test_max_ten_holdings_and_selling_frees_a_slot():
    alloc = tuple((f"US:S{i}", "0.1") for i in range(1, 11))
    c = started(alloc=alloc)
    assert c.ledger.state("p1").holdings_count == 10
    o = c.submit_order("p1", BUY("US:S11", "1"), IN_WINDOW)
    assert "MAX_HOLDINGS" in o.reason
    c.submit_order("p1", SELL("US:S1", all_=True), IN_WINDOW)
    o2 = c.submit_order("p1", BUY("US:S11", "50000"), IN_WINDOW)
    assert o2.status == OrderStatus.ACCEPTED
    run(c, FEB2)
    s = c.ledger.state("p1")
    assert s.holdings_count == 10 and s.shares("US:S11") == 500


def test_cannot_fill_at_a_close_already_known_at_submission():
    m = flat_market(overrides={"US:AAA": {FEB2: "100", FEB3: "105"}, "US:BBB": {FEB2: "100", FEB3: "200"}})
    c = started(m, alloc=(("US:AAA", "0.5"),))
    after_ny_close = utc(2026, 2, 2, 22, 0)  # Feb 2 close (21:00 UTC) is already known
    o = c.submit_order("p1", BUY("US:BBB", "100000"), after_ny_close)
    assert o.status == OrderStatus.ACCEPTED
    run(c, FEB2)
    assert o.status == OrderStatus.ACCEPTED  # must wait for the Feb 3 close
    r = run(c, FEB3)
    assert o.status == OrderStatus.EXECUTED
    assert r.executions[0].price_local == D("200") and r.executions[0].fill_date == FEB3


def test_order_waits_when_price_not_yet_published_then_executes():
    m = flat_market()
    for sid in m.securities:  # provider has only delivered data through Fri 30 Jan so far
        m.fetched_through[sid] = date(2026, 1, 30)
    c = started(m)
    o = c.submit_order("p1", SELL("US:AAA", "100"), IN_WINDOW)
    r = run(c, FEB2)
    assert o.status == OrderStatus.ACCEPTED and not r.executions
    assert c.snapshots[("p1", FEB2)].status == "PROVISIONAL"
    for sid in m.securities:
        m.fetched_through[sid] = FEB2
    r = run(c, FEB2)
    assert o.status == OrderStatus.EXECUTED
    assert c.snapshots[("p1", FEB2)].status == "FINAL"


def test_order_rejected_when_no_price_within_allowed_delay():
    m = flat_market(drop={"US:BBB": set(global_trading_days(FEB2, date(2026, 3, 31)))})
    c = started(m, alloc=(("US:AAA", "0.5"),))
    o = c.submit_order("p1", BUY("US:BBB", "1000"), IN_WINDOW)
    run_through(c, date(2026, 2, 13), start=FEB2)
    assert o.status == OrderStatus.REJECTED and "NO_FILL_PRICE" in o.reason
    assert any(e.kind == "NO_FILL_PRICE" for e in c.exceptions)


def test_double_execution_impossible():
    c = started()
    c.submit_order("p1", SELL("US:AAA", "100"), IN_WINDOW)
    run(c, FEB2)
    n = len(c.ledger.all_entries())
    run(c, FEB2)
    run(c, FEB2)
    assert len(c.ledger.all_entries()) == n
    sell = [e for e in c.ledger.all_entries() if e.kind == EntryKind.SELL][0]
    with pytest.raises(DuplicateEntryError):
        c.ledger.append(sell)


def test_duplicate_submission_with_same_idempotency_key():
    c = started()
    a = c.submit_order("p1", BUY("US:BBB", "1", key="k1"), IN_WINDOW)
    b = c.submit_order("p1", BUY("US:BBB", "1", key="k1"), IN_WINDOW)
    assert a is b and len([o for o in c.orders.values() if o.window_id]) == 1


def test_cancel_rules():
    c = started(participants=("p1", "p2"))
    o = c.submit_order("p1", SELL("US:AAA", "10"), IN_WINDOW)
    with pytest.raises(PermissionError):
        c.cancel_order("p2", o.id, IN_WINDOW)
    c.cancel_order("p1", o.id, IN_WINDOW)
    assert o.status == OrderStatus.CANCELLED
    o2 = c.submit_order("p1", SELL("US:AAA", "10"), IN_WINDOW)
    with pytest.raises(ValueError):
        c.cancel_order("p1", o2.id, WINDOW.closes_at)
    run(c, FEB2)
    assert c.ledger.state("p1").shares("US:AAA") == D("9990")


def test_designated_day_mode_and_historical_override():
    m = flat_market(overrides={"US:BBB": {FEB2: "100", FEB3: "200"}})
    late = utc(2026, 2, 2, 22, 0)  # after the designated day's NY close
    c = started(m, alloc=(("US:AAA", "0.5"),), window_price_mode=WindowPriceMode.DESIGNATED_DAY_CLOSE)
    c.submit_order("p1", BUY("US:BBB", "10000"), late)
    run_through(c, FEB3, start=FEB2)
    assert c.ledger.state("p1").shares("US:BBB") == 50  # filled at FEB3 close 200, not the known 100
    c2 = started(m, alloc=(("US:AAA", "0.5"),), window_price_mode=WindowPriceMode.DESIGNATED_DAY_CLOSE,
                 allow_historical_prices=True)
    c2.submit_order("p1", BUY("US:BBB", "10000"), late)
    run(c2, FEB2)
    assert c2.ledger.state("p1").shares("US:BBB") == 100
    assert any("Historical-price mode" in w for w in c2.settings.warnings())


def test_ledger_refuses_negative_cash_and_negative_shares():
    c = started()
    with pytest.raises(InvariantViolation):
        c.ledger.append(LedgerEntry("p1", EntryKind.BUY, "hack1", FEB2, utc(2026, 2, 2, 21), "US:BBB",
                                    D("1"), D("-5000000")))
    with pytest.raises(InvariantViolation):
        c.ledger.append(LedgerEntry("p1", EntryKind.SELL, "hack2", FEB2, utc(2026, 2, 2, 21), "US:BBB",
                                    D("-1"), D("100")))


def test_rounding_cannot_create_money():
    """Repeated buy/sell round-trips at unchanged prices must never increase cash."""
    m = flat_market(overrides={"KR:DDD": {FRIDAY: "77777"}}, fx_overrides={"KRW": {FRIDAY: "0.000733333"}})
    c = started(m, alloc=(("US:AAA", "0.5"),), fractional_shares=True)
    cash0 = c.ledger.state("p1").cash_usd
    windows = [TradingWindow(f"x{i}", utc(2026, 2, 1 + 7 * i, 16), utc(2026, 2, 3 + 7 * i), None) for i in range(3)]
    c.windows = windows
    for i, w in enumerate(windows):
        t = w.opens_at.replace(hour=17)
        if i % 2 == 0:
            c.submit_order("p1", BUY("KR:DDD", "333.33"), t)
        else:
            c.submit_order("p1", SELL("KR:DDD", all_=True), t)
        run_through(c, w.closes_at.date() + timedelta(days=1), start=w.opens_at.date())
    assert c.ledger.state("p1").cash_usd <= cash0


def test_submission_requires_the_sale_before_the_buy_it_funds():
    c = started()
    early_buy = c.submit_order("p1", BUY("US:BBB", "500000"), IN_WINDOW)
    assert "INSUFFICIENT_CASH" in early_buy.reason  # clear feedback: enter the sell first


def test_execution_layer_runs_sells_before_buys_at_the_same_close():
    """Defence in depth: even if a buy reached the queue before its funding sale, the sale
    executes first when both fill at the same close."""
    from engine.execution import execute_batch
    from engine.models import Order, OrderKind

    c = started(flat_market(overrides={"US:BBB": {FEB2: "50"}}))
    buy = Order("b1", "p1", "US:BBB", OrderSide.BUY, OrderKind.WINDOW, IN_WINDOW, "w1",
                amount_usd=D("500000"), status=OrderStatus.ACCEPTED)
    sell = Order("s1", "p1", "US:AAA", OrderSide.SELL, OrderKind.WINDOW, utc(2026, 2, 1, 18), "w1",
                 sell_all=True, status=OrderStatus.ACCEPTED)
    execute_batch(c.ledger, [buy, sell], c.market, c.settings, {"w1": WINDOW}, utc(2026, 2, 3, 0, 30))
    assert buy.status == sell.status == OrderStatus.EXECUTED
    assert c.ledger.state("p1").shares("US:BBB") == 10000
