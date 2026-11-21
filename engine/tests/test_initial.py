from datetime import date
from decimal import Decimal

import pytest

from engine.calendar import global_trading_days
from engine.models import OrderKind, OrderSide, OrderStatus
from engine.orders import OrderRequest
from engine.settings import InitialPriceMode

from .helpers import DEADLINE, FRIDAY, LAUNCH, SAT, D, flat_market, make_comp, run, run_through, utc


def test_initial_portfolio_fills_at_previous_friday_close_and_fx():
    m = flat_market(
        overrides={"US:AAA": {FRIDAY: "100", LAUNCH: "110"}, "JP:CCC": {FRIDAY: "1000", LAUNCH: "1200"}},
        fx_overrides={"JPY": {FRIDAY: "0.0067", LAUNCH: "0.0070"}},
    )
    c = make_comp(m)
    orders = c.submit_initial_portfolio("p1", [("US:AAA", D("0.5")), ("JP:CCC", D("0.3"))], SAT)
    assert all(o.status == OrderStatus.ACCEPTED for o in orders)
    r = run(c, FRIDAY)
    ex = {e.security_id: e for e in r.executions}
    assert ex["US:AAA"].price_local == D("100") and ex["US:AAA"].quantity == D("5000")
    assert ex["JP:CCC"].price_local == D("1000") and ex["JP:CCC"].fx_usd_per_unit == D("0.0067")
    # 300,000 USD / (1000 JPY * 0.0067) = 44776.1 -> 44776 whole shares
    assert ex["JP:CCC"].quantity == D("44776")
    assert ex["JP:CCC"].gross_usd == D("299999.20")
    # Inception NAV equals the starting capital (no fees)
    assert c.snapshots[("p1", FRIDAY)].nav == D("1000000")
    run(c, LAUNCH)
    expected = D("5000") * 110 + D("44776") * 1200 * D("0.0070") + (D("1000000") - D("500000") - D("299999.20"))
    assert c.snapshots[("p1", LAUNCH)].nav == expected


def test_all_participants_get_identical_reference_price():
    c = make_comp(flat_market(overrides={"US:AAA": {FRIDAY: "123.45"}}), participants=("a", "b"))
    c.submit_initial_portfolio("a", [("US:AAA", D("1"))], SAT)
    c.submit_initial_portfolio("b", [("US:AAA", D("0.2"))], utc(2026, 1, 4, 22, 59))
    r = run(c, FRIDAY)
    assert {e.price_local for e in r.executions} == {D("123.45")}


def test_initial_deadline_is_enforced_server_side():
    c = make_comp(flat_market())
    late = c.submit_order("p1", OrderRequest("US:AAA", OrderSide.BUY, amount_usd=D("1000")), DEADLINE,
                          kind=OrderKind.INITIAL)
    assert late.status == OrderStatus.REJECTED and "DEADLINE_PASSED" in late.reason


def test_initial_weights_validation():
    c = make_comp(flat_market())
    with pytest.raises(ValueError):
        c.submit_initial_portfolio("p1", [("US:AAA", D("0.6")), ("US:BBB", D("0.5"))], SAT)
    orders = c.submit_initial_portfolio("p1", [(f"US:S{i}", D("0.09")) for i in range(1, 12)], SAT)
    assert [o.status for o in orders].count(OrderStatus.ACCEPTED) == 10
    assert "MAX_HOLDINGS" in orders[-1].reason


def test_ineligible_securities_rejected():
    c = make_comp(flat_market())
    for sid in ("US:FUT", "US:OFF", "XX:NOPE"):
        o = c.submit_order("p1", OrderRequest(sid, OrderSide.BUY, amount_usd=D("1000")), SAT, kind=OrderKind.INITIAL)
        assert o.status == OrderStatus.REJECTED


def test_stale_friday_price_is_rejected_not_invented():
    # AAA has no closes in the 8 trading days up to the reference Friday (only Dec 22 exists)
    m = flat_market(drop={"US:AAA": set(global_trading_days(date(2025, 12, 23), FRIDAY))})
    c = make_comp(m)
    c.submit_initial_portfolio("p1", [("US:AAA", D("0.5"))], SAT)
    r = run(c, FRIDAY)
    assert not r.executions
    assert c.orders["O000001"].status == OrderStatus.REJECTED
    assert "STALE_PRICE" in c.orders["O000001"].reason


def test_next_close_initial_mode_fills_at_launch_close():
    m = flat_market(overrides={"US:AAA": {FRIDAY: "100", LAUNCH: "110"}})
    c = make_comp(m, initial_price_mode=InitialPriceMode.NEXT_CLOSE)
    c.submit_initial_portfolio("p1", [("US:AAA", D("0.5"))], SAT)
    r = run(c, LAUNCH)
    assert r.executions[0].price_local == D("110")
    assert r.executions[0].fill_date == LAUNCH


def test_fractional_shares_and_fees():
    c = make_comp(flat_market(overrides={"US:AAA": {FRIDAY: "300"}}), fractional_shares=True,
                  transaction_cost_bps=Decimal("10"))
    c.submit_initial_portfolio("p1", [("US:AAA", D("0.5"))], SAT)
    e = run(c, FRIDAY).executions[0]
    assert e.quantity != e.quantity.to_integral_value()
    assert e.gross_usd + e.fee_usd <= D("500000")
    assert e.fee_usd == (e.gross_usd * D("0.001")).quantize(D("0.01"), rounding="ROUND_UP")
    # Fees reduce NAV: inception NAV < 1,000,000
    # (cost is rounded UP to the cent, so at most 1 cent extra, never in the student's favour)
    nav = c.snapshots[("p1", FRIDAY)].nav
    assert D("1000000") - e.fee_usd - D("0.01") <= nav <= D("1000000") - e.fee_usd


def test_launch_rule_warning_is_exposed_to_admins():
    c = make_comp(flat_market())
    assert any("look-ahead" in w for w in c.settings.warnings())
    c2 = make_comp(flat_market(), initial_price_mode=InitialPriceMode.NEXT_CLOSE)
    assert not c2.settings.warnings()
