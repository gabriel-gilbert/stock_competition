"""Trading any time (trading_mode = CONTINUOUS): every order fills at its market's next close.

Times: New York closes 21:00 UTC in February (16:00 EST); Seoul closes 06:30 UTC (15:30 KST).
"""
from dataclasses import replace
from datetime import date

import pytest

from engine.models import OrderKind, OrderSide, OrderStatus
from engine.orders import OrderRequest
from engine.settings import TradingMode

from .helpers import FEB2, FEB3, SAT, D, flat_market, make_comp, run, run_through, utc

BUY = lambda sid, amt: OrderRequest(sid, OrderSide.BUY, amount_usd=D(amt))
SELL = lambda sid, qty=None, all_=False: OrderRequest(sid, OrderSide.SELL, quantity=None if qty is None else D(qty),
                                                      sell_all=all_)
FEB4, FEB9 = date(2026, 2, 4), date(2026, 2, 9)
MON_0900_BJ = utc(2026, 2, 2, 1, 0)  # Monday 09:00 Beijing: before Seoul's and New York's Monday close


def started(market=None, alloc=(("US:AAA", "1"),), **kw):
    kw.setdefault("trading_mode", TradingMode.CONTINUOUS)
    c = make_comp(market or flat_market(), windows=(), **kw)
    c.submit_initial_portfolio("p1", [(s, D(w)) for s, w in alloc], SAT)
    run_through(c, date(2026, 1, 30))
    return c


def fill_of(c, order):
    return next(e for e in c.ledger.entries_for("p1") if e.ref == order.id and e.kind.value in ("BUY", "SELL"))


def test_order_before_close_fills_at_that_close_after_close_at_the_next():
    m = flat_market(overrides={"US:BBB": {FEB2: "110", FEB3: "120"}})
    c = started(m, alloc=(("US:AAA", "0.5"),))
    just_before = c.submit_order("p1", BUY("US:BBB", "11000"), utc(2026, 2, 2, 20, 59))
    just_after = c.submit_order("p1", BUY("US:BBB", "12000"), utc(2026, 2, 2, 21, 1))
    exactly_at = c.submit_order("p1", BUY("US:BBB", "12000"), utc(2026, 2, 2, 21, 0))  # at the bell: too late
    assert just_before.kind == OrderKind.CONTINUOUS and just_before.status == OrderStatus.ACCEPTED
    run(c, FEB3)
    assert (fill_of(c, just_before).price_local, fill_of(c, just_before).effective_date) == (D("110"), FEB2)
    assert (fill_of(c, just_after).price_local, fill_of(c, just_after).effective_date) == (D("120"), FEB3)
    assert fill_of(c, exactly_at).effective_date == FEB3


def test_weekend_and_holiday_orders_fill_at_the_next_session():
    c = started(flat_market(holidays={"XNYS": {FEB3}}), alloc=(("US:AAA", "0.5"),))
    weekend = c.submit_order("p1", BUY("US:BBB", "1000"), utc(2026, 2, 7, 12))  # Saturday
    after_close = c.submit_order("p1", BUY("US:S1", "1000"), utc(2026, 2, 2, 22))  # Mon after close, Tue holiday
    run_through(c, FEB9, start=FEB2)
    assert fill_of(c, weekend).effective_date == FEB9
    assert fill_of(c, after_close).effective_date == FEB4


def test_no_fill_before_the_close_has_happened():
    c = started(alloc=(("US:AAA", "0.5"),))
    o = c.submit_order("p1", BUY("US:BBB", "1000"), MON_0900_BJ)
    c.run_daily(FEB2, utc(2026, 2, 2, 20, 0))  # one hour before New York closes
    assert o.status == OrderStatus.ACCEPTED
    c.run_daily(FEB2, utc(2026, 2, 2, 22, 0))  # one hour after
    assert o.status == OrderStatus.EXECUTED


@pytest.mark.parametrize("amount,fee", [("10000", "5.00"), ("50000", "10.00"), ("1001", "0.51")])
def test_fee_is_five_bps_rounded_up_and_capped_at_ten_dollars(amount, fee):
    c = started(alloc=(("US:AAA", "0.5"),), fractional_shares=True, transaction_cost_bps=D("5"),
                transaction_cost_cap_usd=D("10"))
    o = c.submit_order("p1", BUY("US:BBB", amount), MON_0900_BJ)
    run(c, FEB2)
    ex = next(e for e in c.ledger.entries_for("p1") if e.ref == o.id and e.kind.value == "FEE")
    assert -ex.cash_delta_usd == D(fee)
    buy = fill_of(c, o)
    assert -buy.cash_delta_usd + D(fee) <= D(amount)  # gross + fee never above the amount


def test_fractional_buy_and_fractional_sell():
    c = started(alloc=(("US:AAA", "0.5"),), fractional_shares=True)
    b = c.submit_order("p1", BUY("US:BBB", "1234.56"), MON_0900_BJ)
    run(c, FEB2)
    assert fill_of(c, b).share_delta == D("12.3456")
    s = c.submit_order("p1", SELL("US:BBB", "2.5"), utc(2026, 2, 3, 1))
    assert s.status == OrderStatus.ACCEPTED
    run(c, FEB3)
    assert c.ledger.state("p1").shares("US:BBB") == D("9.8456")


def test_sell_and_buy_at_the_same_close_sells_first_and_buy_uses_all_cash():
    m = flat_market(overrides={"US:AAA": {FEB3: "90"}})  # AAA falls: less cash than the buy asked for
    c = started(m)  # everything in AAA, no cash
    assert c.ledger.state("p1").cash_usd == 0
    after_monday_close = utc(2026, 2, 2, 22)  # both fill at Tuesday's close
    s = c.submit_order("p1", SELL("US:AAA", all_=True), after_monday_close)
    b = c.submit_order("p1", BUY("US:BBB", "1000000"), after_monday_close)  # estimate at Monday's 100 = 1,000,000
    assert b.status == OrderStatus.ACCEPTED
    run(c, FEB3)
    assert s.status == b.status == OrderStatus.EXECUTED
    state = c.ledger.state("p1")
    assert state.shares("US:BBB") == D("9000")  # 900,000 from the sale, all of it invested
    assert state.cash_usd == 0
    assert "reduced" in (b.reason or "")


def test_a_buy_can_only_use_sells_that_close_before_or_with_it():
    # Hold New York's AAA, want Seoul's DDD: Seoul closes FIRST, so the sale can't fund it.
    c = started()
    c.submit_order("p1", SELL("US:AAA", all_=True), MON_0900_BJ)
    kr = c.submit_order("p1", BUY("KR:DDD", "500000"), MON_0900_BJ)
    assert kr.status == OrderStatus.REJECTED and "INSUFFICIENT_CASH" in kr.reason
    # The other way round works: Seoul's sale closes before New York's buy.
    c2 = started(alloc=(("KR:DDD", "1"),))
    c2.submit_order("p1", SELL("KR:DDD", all_=True), MON_0900_BJ)
    us = c2.submit_order("p1", BUY("US:AAA", "900000"), MON_0900_BJ)
    assert us.status == OrderStatus.ACCEPTED
    run(c2, FEB2)
    assert us.status == OrderStatus.EXECUTED and c2.ledger.state("p1").shares("US:AAA") > 0


def test_later_orders_wait_for_an_earlier_close_that_is_still_missing():
    m = flat_market(fetched_through={**{s: date(2026, 3, 31) for s in ("US:AAA", "US:BBB", "US:ETF")},
                                     "KR:DDD": date(2026, 1, 30)})  # Seoul's Monday close not downloaded yet
    c = started(m, alloc=(("KR:DDD", "0.5"),))
    s = c.submit_order("p1", SELL("KR:DDD", all_=True), MON_0900_BJ)
    b = c.submit_order("p1", BUY("US:BBB", "1000"), MON_0900_BJ)
    run(c, FEB2)
    assert s.status == b.status == OrderStatus.ACCEPTED  # the New York buy waits for the Seoul sale


def test_blocked_security_can_be_sold_but_not_bought():
    c = started(alloc=(("US:AAA", "0.5"),))
    c.market.securities["US:AAA"] = replace(c.market.securities["US:AAA"], eligible=False)
    buy = c.submit_order("p1", BUY("US:AAA", "1000"), MON_0900_BJ)
    sell = c.submit_order("p1", SELL("US:AAA", "10"), MON_0900_BJ)
    assert "INELIGIBLE_SECURITY" in buy.reason
    assert sell.status == OrderStatus.ACCEPTED


def test_cancel_until_the_close_then_too_late():
    c = started(alloc=(("US:AAA", "0.5"),))
    a = c.submit_order("p1", BUY("US:BBB", "1000"), MON_0900_BJ)
    b = c.submit_order("p1", BUY("US:S1", "1000"), MON_0900_BJ)
    assert c.cancel_order("p1", a.id, utc(2026, 2, 2, 20, 59)).status == OrderStatus.CANCELLED
    with pytest.raises(ValueError):
        c.cancel_order("p1", b.id, utc(2026, 2, 2, 21, 0))


def test_trading_opens_only_after_the_initial_deadline_and_only_in_continuous_mode():
    c = started(alloc=(("US:AAA", "0.5"),))
    early = c.submit_order("p1", BUY("US:BBB", "1000"), SAT, kind=OrderKind.CONTINUOUS)
    assert "TRADING_NOT_STARTED" in early.reason
    w = started(alloc=(("US:AAA", "0.5"),), trading_mode=TradingMode.WINDOWS)
    o = w.submit_order("p1", BUY("US:BBB", "1000"), MON_0900_BJ, kind=OrderKind.CONTINUOUS)
    assert "WINDOW_CLOSED" in o.reason


def test_a_pending_order_for_tonight_does_not_make_yesterday_provisional():
    c = started(alloc=(("US:AAA", "0.5"),))
    c.submit_order("p1", BUY("US:BBB", "1000"), MON_0900_BJ)
    c.run_daily(date(2026, 1, 30), utc(2026, 2, 2, 2, 0))
    assert c.snapshots[("p1", date(2026, 1, 30))].status == "FINAL"


def test_fx_is_the_rate_already_published_at_the_close():
    # Seoul closes Monday 06:30 UTC (07:30 Frankfurt), before the ECB publishes Monday's rate at 16:00:
    # the trade uses Friday's rate, whether the job runs an hour later or the next morning.
    m = flat_market(fx_overrides={"KRW": {FEB2: "0.0008"}})
    for job_time in (utc(2026, 2, 2, 7, 35), utc(2026, 2, 3, 0, 30)):
        c = started(m, alloc=(("US:AAA", "0.5"),))
        o = c.submit_order("p1", BUY("KR:DDD", "10000"), MON_0900_BJ)
        c.run_daily(FEB2, job_time)
        assert fill_of(c, o).fx_usd_per_unit == D("0.00075"), job_time
    # New York closes after 16:00 Frankfurt: Monday's own rate applies to a Monday US close.
    assert m.fx_known_at("KRW", utc(2026, 2, 2, 21, 0)).usd_per_unit == D("0.0008")
